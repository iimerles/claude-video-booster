"""Claude Video Booster. Run python scripts/cvb.py --help."""
import argparse
import hashlib
import json
import math
import os
from pathlib import Path
import shutil
import sys
import tempfile


def _configure_stdio():
    for stream in (sys.stdout, sys.stderr):
        reconfigure = getattr(stream, "reconfigure", None)
        if callable(reconfigure):
            try:
                reconfigure(encoding="utf-8")
            except Exception:
                pass


def publish(staged, target, marker):
    try:
        staged.rename(target)
    except OSError:
        if not (target / marker).is_file():
            raise


def fetch(url, root, lang):
    from urllib.parse import urlsplit
    from media import dump, read

    if urlsplit(url).scheme not in {"https", "http"}:
        raise ValueError("Expected an HTTP(S) video URL")
    root.mkdir(parents=True, exist_ok=True)
    target = root / hashlib.sha256((url + "\n" + lang).encode()).hexdigest()[:24]
    if not (target / "download.json").exists():
        try:
            from yt_dlp import YoutubeDL
            from yt_dlp.utils import DownloadError
        except ImportError as exc:
            raise ValueError(
                "Downloading links needs yt-dlp; install with: "
                "python -m pip install yt-dlp (Windows setup already can)"
            ) from exc
        with tempfile.TemporaryDirectory(dir=root) as temp:
            stage = Path(temp) / "source"
            stage.mkdir()
            opts = dict(
                noplaylist=True, quiet=True, format="best/bestvideo", noprogress=True,
                outtmpl=str(stage / "video.%(ext)s"), writesubtitles=True, writeautomaticsub=True,
                subtitleslangs=[lang], subtitlesformat="vtt/srt", socket_timeout=30,
            )
            with YoutubeDL(opts) as dl:
                try:
                    result = dl.extract_info(url, download=True)
                except DownloadError as exc:
                    raise ValueError(
                        "Could not retrieve video; check the link or supply a local copy"
                    ) from exc
                if not result or result.get("entries") is not None:
                    raise ValueError("Expected one video URL")
                filename = Path(dl.prepare_filename(result)).name
            if not (stage / filename).is_file():
                raise ValueError("Downloader did not produce a playable file")
            dump(stage / "download.json", dict(file=filename))
            publish(stage, target, "download.json")
    return target / read(target / "download.json")["file"]


def resolve_source(name, root, lang):
    if name.startswith(("https://", "http://")):
        return fetch(name, root / "sources", lang)
    try:
        p = Path(name).expanduser().resolve(strict=True)
    except FileNotFoundError as exc:
        raise ValueError(
            f"Video file not found: {name}. Check the path, or pass an HTTP(S) URL."
        ) from exc
    if not p.is_file():
        raise ValueError(f"Expected a video file, got: {p}")
    return p


def signature():
    from media import digest
    import av
    from PIL import Image
    import numpy

    folder = Path(__file__).parent
    parts = "".join(
        digest(folder / name) for name in ("cvb.py", "video.py", "media.py", "boards.py")
    )
    versions = f"|av:{av.__version__}|pil:{Image.__version__}|np:{numpy.__version__}"
    return hashlib.sha256((parts + versions).encode()).hexdigest()[:16]


def valid_cache(target):
    from media import read

    if not (target / "MANIFEST.json").is_file():
        return False
    m = read(target / "MANIFEST.json")
    required = [
        "transcript.json",
        "index.txt",
        *(b["file"] for b in m["boards"]),
        *(e["frame"] for e in m["frames"]),
    ]
    if not all((target / n).is_file() for n in required):
        # Incomplete pack: remove and rebuild instead of forcing a new --out.
        shutil.rmtree(target, ignore_errors=True)
        return False
    return True


def prepare(a):
    from PIL import Image
    from boards import clock, layout, patches, render, W, H
    from media import digest, dump, read, sidecar, transcript
    from video import choose, frame_images, metadata, scan, thin

    root = Path(a.out).expanduser().resolve()
    src = resolve_source(a.source, root, a.lang)
    info = metadata(src)
    start, end = a.start, a.end if a.end is not None else info["duration"]
    if end is None:
        raise ValueError("Unknown duration; supply --end in seconds")
    if info["duration"]:
        end = min(end, info["duration"])
    if not math.isfinite(end) or not 0 <= start < end:
        raise ValueError(
            "Expected a nonempty time window within the video; check --start and --end (seconds)"
        )
    sub = sidecar(src, a.subs)
    key = dict(
        src=str(src), sha256=digest(src), subtitles=digest(sub) if sub else None,
        subtitle_name=sub.name if sub else None, code=signature(), mode=a.mode,
        window=[start, end], sampler=a.sampler, layout=a.layout, focus=a.focus,
        max_frames=a.max_frames, max_boards=a.max_boards, vision_budget=a.vision_budget,
        asr=str(Path(a.asr_model).resolve()) if a.asr_model else None,
    )
    target = root / ("video-" + hashlib.sha256(json.dumps(key, sort_keys=True).encode()).hexdigest()[:20])
    if valid_cache(target):
        return target
    root.mkdir(parents=True, exist_ok=True)
    with tempfile.TemporaryDirectory(dir=root) as temp:
        out = Path(temp) / "pack"
        out.mkdir()
        cues, kind, warnings = transcript(src, sub, a.asr_model, start, end)
        if not cues and info["audio"]:
            warnings.append("No speech evidence in this window.")
        dump(out / "transcript.json", cues)
        entries, boards, routes = [], [], []
        hz = 8 if a.mode == "verify" else 4
        seen = candidates = original_tokens = 0
        effective_layout = None
        if a.mode != "speech":
            points = scan(src, start, end, hz)
            seen = len(points)
            if a.sampler == "uniform":
                rows = [(p, "uniform", False) for p in points]
            else:
                rows, routes = choose(points, start, end, a.sampler, a.focus == "text")
            candidates = len(rows)
            first = dict(pts=points[0].pts)
            probe = frame_images(src, [first], start, end)
            try:
                _, im = next(probe)
                im.thumbnail((W, H))
                size = im.size
            finally:
                probe.close()
            # Prefer display dimensions from the decoded (possibly rotated) frame.
            info = dict(info, width=size[0], height=size[1])
            limit = min(candidates, a.max_frames)
            effective_layout = a.layout
            if effective_layout == "auto":
                effective_layout = "adaptive" if a.focus == "text" or a.mode == "verify" else "equal"
            while limit:
                if a.sampler == "uniform":
                    from video import nearest
                    times = [p.t for p in points]
                    ids = sorted({nearest(times, start + (i + .5) * (end - start) / limit) for i in range(limit)})
                    selected = [rows[i] for i in ids]
                else:
                    selected = thin(rows, limit)
                pages = layout(selected, size, effective_layout)
                tokens = sum(patches(*s) for _, s in pages)
                if len(pages) <= a.max_boards and (a.vision_budget is None or tokens <= a.vision_budget):
                    break
                limit -= 1
            if not limit:
                raise ValueError("Budget cannot fit one cell; increase --vision-budget or use --mode speech")
            (out / "frames").mkdir()
            (out / "boards").mkdir()
            for n, (p, reason, large) in enumerate(selected, 1):
                entries.append(dict(
                    id=n, pts=p.pts, time=p.t, reason=reason,
                    frame=f"frames/frame_{n:03}.jpg",
                ))
            for e, im in frame_images(src, entries, start, end):
                im.thumbnail((W, H), Image.Resampling.LANCZOS)
                e["size"] = list(im.size)
                im.save(out / e["frame"], quality=92, subsampling=0)
                original_tokens += patches(*im.size)
            boards = render(out, entries, pages)
        index = [f'#{e["id"]:03} {clock(e["time"])} {e["board"]} {e["reason"]}' for e in entries]
        index.extend(f'[{clock(c["start"])} - {clock(c["end"])}] {c["text"]}' for c in cues)
        (out / "index.txt").write_text("\n".join(index) + "\n", encoding="utf-8")
        stamps = [start, *(e["time"] for e in entries), end]
        cost = dict(
            profile="Claude standard 28px patches; visual input only", images=len(boards),
            visual_tokens_est=sum(b["visual_tokens_est"] for b in boards),
            separate_frame_tokens_est=original_tokens, actual_usage=None,
            index_characters=sum(map(len, index)),
            board_bytes=sum((out / b["file"]).stat().st_size for b in boards),
        )
        dump(out / "MANIFEST.json", dict(
            schema=1, config=key, media=info, transcript_source=kind,
            routes=routes, probe_hz=hz if entries else 0, probe_samples=seen,
            candidate_frames=candidates, kept=len(entries),
            max_unsampled_seconds=max(b - a for a, b in zip(stamps, stamps[1:])),
            layout_used=effective_layout if entries else None,
            frames=entries, boards=boards, cost=cost, warnings=warnings,
        ))
        publish(out, target, "MANIFEST.json")
    return target


def zoom(a):
    from media import digest, read
    from video import frame_images

    pack = Path(a.pack).expanduser().resolve()
    marker = pack / "MANIFEST.json"
    if not marker.is_file():
        raise ValueError(
            f"No evidence pack at {pack}; run prepare first and pass the pack directory from its JSON output"
        )
    manifest = read(marker)
    entries = [e for e in manifest["frames"] if e["id"] == a.id]
    if not entries:
        raise ValueError(
            f"Unknown cell id {a.id}; open index.txt in the pack and pick an existing #id"
        )
    src = Path(a.source or manifest["config"]["src"])
    if digest(src) != manifest["config"]["sha256"]:
        raise ValueError(
            "The source video differs from this pack; pass --source with the original file"
        )
    at = entries[0]["time"]
    for _, im in frame_images(src, entries, max(0, at - 1), at + 1):
        dest = pack / "zoom" / f"cell_{a.id:03}.png"
        dest.parent.mkdir(exist_ok=True)
        with tempfile.NamedTemporaryFile(dir=dest.parent, suffix=".png", delete=False) as tmp:
            tmpname = Path(tmp.name)
        try:
            im.save(tmpname)
            os.replace(tmpname, dest)
        finally:
            tmpname.unlink(missing_ok=True)
        print(dest)


def positive(s):
    v = int(s)
    if v < 1:
        raise argparse.ArgumentTypeError("must be positive")
    return v


def main():
    _configure_stdio()
    parser = argparse.ArgumentParser(description=__doc__)
    subs = parser.add_subparsers(dest="cmd", required=True)
    p = subs.add_parser("prepare", help="prepare or reuse a local evidence pack")
    p.add_argument("source", help="local file or video URL")
    p.add_argument("--out", default="cvb-out")
    p.add_argument("--mode", choices=["economy", "verify", "speech"], default="economy")
    p.add_argument("--sampler", choices=["auto", "shots", "detail", "uniform"], default="auto")
    p.add_argument("--focus", choices=["overview", "text"], default="overview")
    p.add_argument("--layout", choices=["auto", "adaptive", "equal"], default="auto")
    p.add_argument("--start", type=float, default=0)
    p.add_argument("--end", type=float)
    p.add_argument("--max-frames", type=positive)
    p.add_argument("--max-boards", type=positive)
    p.add_argument("--vision-budget", type=positive)
    p.add_argument("--lang", default="zh.*", help="yt-dlp caption language pattern")
    p.add_argument("--subs", help="explicit UTF-8 SRT or VTT")
    p.add_argument("--asr-model", help="existing local faster-whisper model directory")
    z = subs.add_parser("zoom", help="recover the original frame of a numbered cell")
    z.add_argument("pack")
    z.add_argument("--id", required=True, type=positive)
    z.add_argument("--source", help="relocated original")
    c = subs.add_parser("cloud", help="send a local video to Gemini, optionally after a local preview")
    c.add_argument("source")
    c.add_argument("--model", required=True)
    c.add_argument("--question", required=True)
    c.add_argument("--send", action="store_true", help="authorize uploading the video to Google")
    c.add_argument("--max-input-tokens", type=positive)
    q = subs.add_parser("ask", help="preview, count or answer using a local pack and the Claude API")
    q.add_argument("pack")
    q.add_argument("--model", required=True)
    q.add_argument("--question", required=True)
    q.add_argument("--view", choices=["boards", "frames"], default="boards")
    send = q.add_mutually_exclusive_group()
    send.add_argument("--count", action="store_true", help="send evidence to Anthropic for input counting")
    send.add_argument("--send", action="store_true", help="count then request a paid answer from Anthropic")
    q.add_argument("--max-input-tokens", type=positive)
    q.add_argument("--max-output-tokens", type=positive, default=800)
    a = parser.parse_args()
    if a.cmd == "zoom":
        zoom(a)
    elif a.cmd == "ask":
        from vision import ask
        print(json.dumps(ask(a), ensure_ascii=False))
    elif a.cmd == "cloud":
        from cloud import answer
        print(json.dumps(answer(a), ensure_ascii=False))
    else:
        a.max_frames = a.max_frames or (96 if a.mode == "verify" else 36)
        a.max_boards = a.max_boards or (12 if a.mode == "verify" else 4)
        if a.max_frames > 512:
            raise ValueError("Use a window or at most 512 frames per pack")
        from media import read
        folder = prepare(a)
        m = read(folder / "MANIFEST.json")
        print(json.dumps(
            dict(pack=str(folder), kept=m["kept"], cost=m["cost"], warnings=m["warnings"]),
            ensure_ascii=False,
        ))


if __name__ == "__main__":
    try:
        main()
    except FileNotFoundError as exc:
        where = exc.filename or exc
        sys.exit(f"cvb: File not found: {where}. Check the path and try again.")
    except ImportError as exc:
        name = getattr(exc, "name", None) or str(exc)
        sys.exit(
            f"cvb: Missing dependency ({name}). "
            "Windows: .\\cvb.cmd setup. "
            "Other platforms: python -m pip install -r requirements.txt"
        )
    except (OSError, ValueError, RuntimeError, KeyError, TypeError) as exc:
        sys.exit(f"cvb: {exc}")
