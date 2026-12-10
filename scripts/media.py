"""Input identity, optional local speech recognition, and timestamped captions."""
import hashlib
import html
import json
import re
import subprocess
from pathlib import Path

import av


def digest(path):
    with open(path,"rb") as f:
        return hashlib.file_digest(f,"sha256").hexdigest()


def dump(path, obj):
    path.write_text(json.dumps(obj,ensure_ascii=False,indent=2),encoding="utf-8")


def read(path):
    return json.loads(path.read_text(encoding="utf-8"))


def stamp(s):
    parts = s.replace(",",".").split(":")
    value = 0.
    for p in parts:
        value = value*60+float(p)
    return value


def parse_subs(text):
    text = text.lstrip("\ufeff").replace("\r\n","\n").replace("\r","\n")
    pattern = r"(?m)^(?P<a>(?:\d+:)?\d{2}:\d{2}[.,]\d+)\s+-->\s+(?P<b>(?:\d+:)?\d{2}:\d{2}[.,]\d+)[^\n]*\n(?P<text>[\s\S]*?)(?=\n[ \t]*\n|\Z)"
    cues = []
    for m in re.finditer(pattern,text):
        line = html.unescape(re.sub("<[^>]*>","",m["text"])).strip()
        a,b = stamp(m["a"]),stamp(m["b"])
        if line and b>a:
            cues.append(dict(start=a,end=b,text=line))
    return cues


def sidecar(source, explicit):
    if explicit:
        p = Path(explicit).expanduser().resolve(strict=True)
        if p.suffix.lower() not in (".srt",".vtt"):
            raise ValueError("Expected UTF-8 SRT or WebVTT captions")
        return p
    choices = sorted(p for p in source.parent.iterdir() if p.is_file()
                     and p.suffix.lower() in (".srt",".vtt")
                     and (p.stem==source.stem or p.stem.startswith(source.stem+".")))
    return min(choices,key=lambda p:(p.stem!=source.stem,p.suffix!=".srt",p.name)) if choices else None


def transcript(source, sub, model, start, end):
    warnings, cues, source_type = [], [], "none"
    if sub:
        cues = parse_subs(sub.read_text(encoding="utf-8-sig"))
        source_type = sub.name
        if not cues:
            raise ValueError(f"No readable timestamped cues in {sub.name}")
    else:
        with av.open(str(source)) as c:
            embedded = bool(c.streams.subtitles)
        if embedded:
            try:
                result = subprocess.run(["ffmpeg","-nostdin","-v","error","-i",str(source),
                                        "-map","0:s:0","-f","srt","pipe:1"],
                                        capture_output=True,check=True)
                cues = parse_subs(result.stdout.decode("utf-8-sig"))
                if cues:
                    source_type = "embedded"
            except (OSError,subprocess.CalledProcessError,UnicodeError):
                warnings.append("Embedded subtitles unavailable; supply an SRT/VTT sidecar.")
        if not cues and model:
            try:
                from faster_whisper import WhisperModel
            except ImportError as exc:
                raise ValueError("Install faster-whisper for local ASR") from exc
            local = Path(model).resolve(strict=True)
            engine = WhisperModel(str(local),device="cpu",compute_type="int8",local_files_only=True)
            segments,_ = engine.transcribe(str(source),vad_filter=True)
            cues = [dict(start=s.start,end=s.end,text=s.text.strip()) for s in segments]
            source_type = "asr:"+local.name
    selected = [dict(start=max(start,r["start"]),end=min(end,r["end"]),text=r["text"])
                for r in cues if r["end"]>start and r["start"]<end]
    return selected, source_type, warnings

