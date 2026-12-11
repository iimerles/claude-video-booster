"""Timestamp-preserving local video sampling. The scan retains metrics, not decoded frames."""
from bisect import bisect_left
from dataclasses import dataclass
from itertools import groupby
from statistics import median

import av
import numpy as np
from PIL import Image


def origin(container):
    return (container.start_time or 0) / av.time_base


def video_stream(container):
    tracks = [v for v in container.streams.video if not v.disposition.attached_pic & v.disposition]
    if not tracks:
        raise ValueError("No playable video stream")
    return tracks[0]


def metadata(path):
    with av.open(str(path)) as c:
        v = video_stream(c)
        duration = c.duration / av.time_base if c.duration else None
        if v.duration is not None:
            duration = float(((v.start_time or 0) + v.duration) * v.time_base) - origin(c)
        width, height = v.width, v.height
        # Prefer display size when a rotation side-data is present.
        rotation = getattr(v, "rotation", 0) or 0
        if abs(rotation) % 180 == 90:
            width, height = height, width
        return dict(duration=duration, width=width, height=height,
                    audio=bool(c.streams.audio), subtitles=len(c.streams.subtitles))


def decoded(container, start, end):
    v = video_stream(container)
    v.thread_type = "AUTO"
    zero = origin(container)
    if start > 0:
        container.seek(int((start + zero) / v.time_base), stream=v, backward=True)
    for f in container.decode(v):
        if f.pts is None:
            continue
        t = float(f.pts * f.time_base) - zero
        if end is not None and t >= end:
            break
        if t >= start - 1e-7:
            yield f, max(0, t)


@dataclass
class Point:
    pts: int
    t: float
    change: float
    local: float
    keep: str


def differences(a, b):
    d = np.abs(a - b).mean(axis=2)
    # The strongest of 64 regions can detect a changed line in a static editor.
    return float(d.mean()), float(d.reshape(8, 8, 8, 16).mean(axis=(1, 3)).max())


def fine_change(a, b):
    # Mean of four most changed 8x8 blocks; robust to single-pixel codec noise.
    tiles = np.abs(a-b).reshape(24,8,40,8).mean(axis=(1,3)).ravel()
    return float(np.partition(tiles,-4)[-4:].mean())


def scan(path, start, end, hz):
    points = []
    previous = reference = fine_reference = None
    next_time = start
    last_kept = start
    with av.open(str(path)) as c:
        for f, t in decoded(c, start, end):
            if t + 1e-7 < next_time:
                continue
            next_time = start + (int((t - start + 1e-7) * hz) + 1) / hz
            fine = f.reformat(width=320, height=192, format="gray").to_ndarray().astype(np.int16)
            sig = f.reformat(width=128, height=64, format="rgb24").to_ndarray().astype(np.int16)
            delta, local = (0., 0.) if previous is None else differences(sig, previous)
            reason = ""
            if reference is None:
                reason = "first"
            else:
                drift, peak = differences(sig, reference)
                if drift >= 12:
                    reason = "scene-change"
                elif peak >= 10 or fine_change(fine, fine_reference) >= 9:
                    reason = "regional-change"
                elif t - last_kept >= 12:
                    reason = "coverage"
            if reason:
                reference, fine_reference, last_kept = sig, fine, t
            points.append(Point(f.pts, t, delta, local, reason))
            previous = sig
    if not points:
        raise ValueError("No displayable frames in the requested interval")
    return points


def nearest(times, at):
    i = bisect_left(times, at)
    return min({max(0, i-1), min(len(times)-1, i)}, key=lambda j: (abs(times[j]-at), j))


def choose(points, start, end, sampler, detail):
    selected, routes = [], []
    seen = set()

    def take(p, reason, large):
        if p.pts in seen:
            return
        seen.add(p.pts)
        selected.append((p, reason, large))

    for _, iterator in groupby(points, key=lambda p: int((p.t-start) // 12)):
        part = list(iterator)
        cuts = [i for i in range(1, len(part)) if part[i].change >= 28]
        span = max(.25, part[-1].t - part[0].t)
        route = sampler
        if route == "auto":
            active = sum(p.change >= 6 for p in part) / len(part)
            route = "shots" if not detail and (len(cuts)/span >= .22 or active >= .5) else "detail"
        routes.append(dict(first=part[0].t, last=part[-1].t, route=route, cuts=len(cuts)))
        if route == "detail":
            for i, p in enumerate(part):
                if i == 0 or p.keep:
                    take(p, p.keep or "segment-start", detail or p.keep in {"regional-change","first"})
        else:
            times = [p.t for p in part]
            bounds = [0, *cuts, len(part)]
            for lo, hi in zip(bounds, bounds[1:]):
                p = part[nearest(times, (part[lo].t + part[hi-1].t)/2)]
                take(p, "shot-midpoint", times[hi-1]-times[lo] >= 3)
                # Preserve movement inside long uncut shots.
                if times[hi-1]-times[lo] >= 5 and median(x.change for x in part[lo:hi]) > 3:
                    for q in (part[lo], part[hi-1]):
                        take(q, "motion-context", False)
    return sorted(selected, key=lambda row: row[0].t), routes


def thin(rows, limit):
    if len(rows) <= limit:
        return rows
    if limit == 1:
        return [rows[len(rows)//2]]
    # Cover the entire time range. One item from each nonempty time bin first.
    lo, hi = rows[0][0].t, rows[-1][0].t
    buckets = {}
    for i, (p, reason, large) in enumerate(rows):
        b = min(limit-1, int((p.t-lo) / max(hi-lo, 1e-9) * limit))
        middle = lo + (b+.5) * (hi-lo)/limit
        priority = (reason != "coverage", -abs(p.t-middle), p.local)
        if b not in buckets or priority > buckets[b][0]:
            buckets[b] = (priority, i)
    keep = {i for _, i in buckets.values()}
    if len(keep) < limit:
        extra = [i for i in range(len(rows)) if i not in keep]
        n = limit-len(keep)
        keep.update(extra[int((k+.5)*len(extra)/n)] for k in range(n))
    return [rows[i] for i in sorted(keep)]


def frame_images(path, entries, start, end):
    # Map pts -> list of entries so duplicate pts still yield one image each.
    wanted = {}
    for e in entries:
        wanted.setdefault(e["pts"], []).append(e)
    with av.open(str(path)) as c:
        stream = video_stream(c)
        sar = float(stream.sample_aspect_ratio or 1)
        for f, _ in decoded(c, start, end):
            if f.pts not in wanted:
                continue
            im = f.to_image().convert("RGB")
            if sar > 0 and abs(sar-1) > .001:
                im = im.resize((max(1, round(im.width*sar)), im.height), Image.Resampling.LANCZOS)
            if f.rotation:
                im = im.rotate(f.rotation, expand=True)
            group = wanted.pop(f.pts)
            for i, e in enumerate(group):
                yield e, im if i == len(group) - 1 else im.copy()
            if not wanted:
                return
    if wanted:
        raise ValueError("Could not recover selected source timestamps")
