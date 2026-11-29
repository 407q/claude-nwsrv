"""Audio formats and conversion with ffmpeg.

A format is written as a short spec string:
  keep            leave the file as it is
  flac:8          FLAC, compression level 0-8 (lossless either way)
  wav             WAV LPCM (16 or 24 bit, following the source)
  mp3:320 / v0    MP3 CBR kbps, or VBR V0
  aac:256         AAC in .m4a, kbps
  vorbis:q6       Ogg Vorbis, quality 0-10
  opus:160        Ogg Opus, kbps
"""
import subprocess
from pathlib import Path

FORMATS = {
    "flac": {"ext": "flac", "label": "FLAC", "lossless": True, "q": [str(i) for i in range(9)], "default": "8"},
    "wav": {"ext": "wav", "label": "WAV", "lossless": True, "q": [], "default": ""},
    "mp3": {"ext": "mp3", "label": "MP3", "lossless": False, "q": ["128", "192", "256", "320", "v0"], "default": "320"},
    "aac": {"ext": "m4a", "label": "AAC", "lossless": False, "q": ["128", "192", "256", "320"], "default": "256"},
    "vorbis": {"ext": "ogg", "label": "Vorbis", "lossless": False, "q": ["q3", "q5", "q6", "q8", "q10"], "default": "q6"},
    "opus": {"ext": "opus", "label": "Opus", "lossless": False, "q": ["96", "128", "160", "192", "256"], "default": "160"},
}

# What a file already is, from the codec name the tag reader reports.
CODEC_FORMAT = {"FLAC": "flac", "WAV": "wav", "MP3": "mp3", "AAC": "aac", "VORBIS": "vorbis", "OPUS": "opus"}


def parse(spec: str):
    """-> (format or 'keep', quality)"""
    spec = (spec or "keep").strip().lower()
    if spec in ("", "keep", "auto"):
        return spec or "keep", ""
    fmt, _, q = spec.partition(":")
    if fmt not in FORMATS:
        return "keep", ""
    info = FORMATS[fmt]
    if info["q"] and q not in info["q"]:
        q = info["default"]
    return fmt, q if info["q"] else ""


def normalize(spec: str, allow_auto=False) -> str:
    fmt, q = parse(spec)
    if fmt == "auto" and allow_auto:
        return "auto"
    if fmt in ("keep", "auto"):
        return "keep"
    return f"{fmt}:{q}" if q else fmt


def needed(spec: str, codec: str, explicit: bool) -> bool:
    """Does a file with this codec have to be converted to reach `spec`?
    Automatic conversion (device default) never re-encodes into the same
    format; an explicit choice re-encodes lossy files (to change bitrate)."""
    fmt, _ = parse(spec)
    if fmt == "keep":
        return False
    same = CODEC_FORMAT.get((codec or "").upper()) == fmt
    if not same:
        return True
    return explicit and not FORMATS[fmt]["lossless"]


def ext_for(spec: str, fallback: str) -> str:
    fmt, _ = parse(spec)
    return FORMATS[fmt]["ext"] if fmt in FORMATS else fallback


def convert(src: Path, spec: str, out_dir: Path, bits: int = 16) -> Path:
    """Encode `src` into `out_dir`. Tags and artwork are written afterwards
    by the caller, so the stream is all that is carried over."""
    fmt, q = parse(spec)
    out = out_dir / f"{src.stem}.{FORMATS[fmt]['ext']}"
    args = ["ffmpeg", "-nostdin", "-v", "error", "-y", "-i", str(src), "-map", "0:a:0", "-map_metadata", "-1"]
    if fmt == "flac":
        args += ["-c:a", "flac", "-compression_level", q]
    elif fmt == "wav":
        args += ["-c:a", "pcm_s24le" if bits > 16 else "pcm_s16le"]
    elif fmt == "mp3":
        args += ["-c:a", "libmp3lame"] + (["-q:a", "0"] if q == "v0" else ["-b:a", f"{q}k"])
    elif fmt == "aac":
        args += ["-c:a", "aac", "-b:a", f"{q}k", "-movflags", "+faststart"]
    elif fmt == "vorbis":
        args += ["-c:a", "libvorbis", "-q:a", q[1:]]
    elif fmt == "opus":
        args += ["-c:a", "libopus", "-b:a", f"{q}k"]
    r = subprocess.run(args + [str(out)], capture_output=True, text=True)
    if r.returncode != 0:
        raise RuntimeError(r.stderr.strip()[-300:] or "ffmpeg failed")
    return out


def catalog():
    return {k: {"label": v["label"], "q": v["q"], "default": v["default"], "lossless": v["lossless"]}
            for k, v in FORMATS.items()}
