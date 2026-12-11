"""Reproduce input-volume and event-coverage comparisons through the public CLI."""
import argparse
import json
from pathlib import Path
import shutil
import subprocess
import sys
import time

from .fixture import make

CLI = Path(__file__).resolve().parents[1]/"scripts"/"cvb.py"


def prepare(src, root, *args):
    command = [sys.executable,"-B","-X","utf8",str(CLI),"prepare",str(src),"--out",str(root),*args]
    t = time.perf_counter()
    r = subprocess.run(command,capture_output=True,text=True,encoding="utf-8")
    if r.returncode:
        raise RuntimeError(r.stderr)
    return Path(json.loads(r.stdout)["pack"]),round(time.perf_counter()-t,3)


def benchmark(folder, film=None):
    if folder.exists() and any(folder.iterdir()):
        raise ValueError("Use a new or empty benchmark output directory")
    tutorial,events = make(folder/"sources")
    sources = [("tutorial",tutorial,events)]
    if film:
        sources.append(("film",film,[]))
    summary = []
    for name,src,truth in sources:
        reference_n = None
        for approach in ("auto","uniform","shots","detail","adaptive","separate"):
            sampler = approach if approach in ("uniform","shots","detail") else "auto"
            args = ["--sampler",sampler,"--max-frames",str(reference_n or 36)]
            if approach=="adaptive":
                args.extend(["--layout","adaptive","--max-boards","32"])
            pack,seconds = prepare(src,folder/"packs",*args)
            m = json.loads((pack/"MANIFEST.json").read_text(encoding="utf-8"))
            if approach=="auto":
                reference_n = m["kept"]
            # Compare the exact auto frames for the no-packing and adaptive-layout arms.
            times = [r["time"] for r in m["frames"]]
            found = [state for a,b,state,_ in truth if any(a<=t<b for t in times)]
            files = [r["file"] for r in m["boards"]]
            tokens = m["cost"]["visual_tokens_est"]
            if approach=="separate":
                files = [r["frame"] for r in m["frames"]]
                tokens = m["cost"]["separate_frame_tokens_est"]
            arm = folder/"inputs"/approach/name
            arm.mkdir(parents=True,exist_ok=True)
            for i,f in enumerate(files,1):
                shutil.copyfile(pack/f,arm/f"image_{i:03}.jpg")
            if approach=="separate":
                (arm/"timestamps.txt").write_text("\n".join(
                    f"image_{i:03}.jpg  {t:.3f}s" for i,t in enumerate(times,1)),encoding="utf-8")
            summary.append(dict(sample=name,arm=approach,frames=len(times),images=len(files),
                                estimated_visual_tokens=tokens,bytes=sum((pack/f).stat().st_size for f in files),
                                event_hits=len(found) if truth else None,events_total=len(truth) if truth else None,
                                observed=found,times=times,seconds_including_cache_lookup=seconds,
                                routes=[r["route"] for r in m["routes"]]))
    (folder/"results.json").write_text(json.dumps(summary,indent=2),encoding="utf-8")
    for row in summary:
        print(*(row[k] for k in ("sample","arm","frames","images","estimated_visual_tokens","event_hits")))


if __name__=="__main__":
    p = argparse.ArgumentParser()
    p.add_argument("--out",type=Path,required=True)
    p.add_argument("--film",type=Path)
    a = p.parse_args()
    benchmark(a.out,a.film)

