"""Input identity, optional local speech recognition, and timestamped captions."""
import hashlib
import html
import json
import os
import re
import subprocess
import tempfile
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
    # Hours may be one or more digits, or omitted. Minutes/seconds stay two digits.
    pattern = r"(?m)^(?P<a>\d+:\d{1,2}:\d{2}[.,]\d+|\d{1,2}:\d{2}[.,]\d+)\s+-->\s+(?P<b>\d+:\d{1,2}:\d{2}[.,]\d+|\d{1,2}:\d{2}[.,]\d+)[^\n]*\n(?P<text>[\s\S]*?)(?=\n[ \t]*\n|\Z)"
    cues = []
    dropped = 0
    for m in re.finditer(pattern,text):
        line = html.unescape(re.sub("<[^>]*>","",m["text"])).strip()
        a,b = stamp(m["a"]),stamp(m["b"])
        if line and b>a:
            cues.append(dict(start=a,end=b,text=line))
        else:
            dropped += 1
    return cues, dropped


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


def _window_wav(source, start, end):
    """Decode only the requested audio window into a temporary WAV for ASR."""
    fd, name = tempfile.mkstemp(suffix=".wav")
    os.close(fd)
    path = Path(name)
    try:
        with av.open(str(source)) as src, av.open(str(path), "w") as dst:
            astreams = list(src.streams.audio)
            if not astreams:
                raise ValueError("No audio stream for ASR")
            ain = astreams[0]
            aout = dst.add_stream("pcm_s16le", rate=16000)
            aout.layout = "mono"
            resampler = av.AudioResampler(format="s16", layout="mono", rate=16000)
            zero = (src.start_time or 0) / av.time_base
            if start > 0:
                src.seek(int((start + zero) / ain.time_base), stream=ain, backward=True)
            for frame in src.decode(ain):
                if frame.pts is None:
                    continue
                t = float(frame.pts * frame.time_base) - zero
                if t + float(frame.samples / (frame.sample_rate or 16000)) < start:
                    continue
                if t >= end:
                    break
                for rf in resampler.resample(frame):
                    for packet in aout.encode(rf):
                        dst.mux(packet)
            for packet in aout.encode(None):
                dst.mux(packet)
        return path
    except Exception:
        path.unlink(missing_ok=True)
        raise


def transcript(source, sub, model, start, end):
    warnings, cues, source_type = [], [], "none"
    dropped = 0
    if sub:
        cues, dropped = parse_subs(sub.read_text(encoding="utf-8-sig"))
        source_type = sub.name
        if dropped:
            warnings.append(f"Skipped {dropped} subtitle cue(s) with empty text or non-positive duration.")
        if not cues:
            raise ValueError(f"No readable timestamped cues in {sub.name}")
    else:
        with av.open(str(source)) as c:
            embedded = bool(c.streams.subtitles)
        if embedded:
            try:
                result = subprocess.run(
                    ["ffmpeg","-nostdin","-v","error","-i",str(source),
                     "-map","0:s:0","-f","srt","pipe:1"],
                    capture_output=True, check=True, timeout=120,
                )
                cues, dropped = parse_subs(result.stdout.decode("utf-8-sig"))
                if dropped:
                    warnings.append(f"Skipped {dropped} embedded subtitle cue(s).")
                if cues:
                    source_type = "embedded"
            except FileNotFoundError:
                warnings.append(
                    "Embedded subtitles need ffmpeg on PATH; install ffmpeg or supply an SRT/VTT sidecar."
                )
            except (OSError, subprocess.CalledProcessError, UnicodeError, subprocess.TimeoutExpired):
                warnings.append("Embedded subtitles unavailable; supply an SRT/VTT sidecar.")
        if not cues and model:
            try:
                from faster_whisper import WhisperModel
            except ImportError as exc:
                raise ValueError("Install faster-whisper for local ASR") from exc
            local = Path(model).resolve(strict=True)
            engine = WhisperModel(str(local),device="cpu",compute_type="int8",local_files_only=True)
            wav = _window_wav(source, start, end)
            try:
                segments,_ = engine.transcribe(str(wav),vad_filter=True)
                cues = [dict(start=start+s.start, end=start+s.end, text=s.text.strip())
                        for s in segments if s.text and s.text.strip()]
            finally:
                wav.unlink(missing_ok=True)
            source_type = "asr:"+local.name
    selected = [dict(start=max(start,r["start"]),end=min(end,r["end"]),text=r["text"])
                for r in cues if r["end"]>start and r["start"]<end]
    return selected, source_type, warnings
