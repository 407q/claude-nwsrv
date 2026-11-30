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


def exceeds(rate: int, bits: int, limits: dict | None) -> bool:
    """Is the file beyond what the device can play (sample rate / bit depth)?"""
    if not limits:
        return False
    return bool((limits.get("max_rate") and rate > limits["max_rate"]) or
                (limits.get("max_bits") and bits > limits["max_bits"]))


def resolve(spec: str, codec: str, explicit: bool, rate=0, bits=0, limits=None) -> str:
    """The spec to actually encode to, or 'keep' when the file can go as it is.

    - An explicit choice re-encodes lossy files of the same format (to change bitrate).
    - Automatic conversion (device default) never re-encodes into the same format,
      and never turns a lossy file into a lossless one (bigger, not better).
    - Whatever was chosen, a file beyond the device's limits is brought within
      them; "keep" then means "same format, lower rate/depth"."""
    fmt, _ = parse(spec)
    src = CODEC_FORMAT.get((codec or "").upper())
    if fmt not in ("keep", "auto"):
        same = src == fmt
        lossy_to_lossless = src and not FORMATS[src]["lossless"] and FORMATS[fmt]["lossless"]
        if not same and not (lossy_to_lossless and not explicit):
            return normalize(spec)
        if same and explicit and not FORMATS[fmt]["lossless"]:
            return normalize(spec)
    if exceeds(rate, bits, limits):
        if fmt not in ("keep", "auto") and (src == fmt or not src):
            return normalize(spec)
        if src in ("flac", "wav"):
            return "flac:8" if src == "flac" else "wav"
        return normalize(spec) if fmt not in ("keep", "auto") else "keep"
    return "keep"


def needed(spec: str, codec: str, explicit: bool, rate=0, bits=0, limits=None) -> bool:
    return resolve(spec, codec, explicit, rate, bits, limits) != "keep"


def ext_for(spec: str, fallback: str) -> str:
    fmt, _ = parse(spec)
    return FORMATS[fmt]["ext"] if fmt in FORMATS else fallback


def convert(src: Path, spec: str, out_dir: Path, bits: int = 16, rate: int = 0, limits: dict | None = None) -> Path:
    """Encode `src` into `out_dir`, within the device's limits. Tags and
    artwork are written afterwards by the caller, so only the stream is carried over."""
    fmt, q = parse(spec)
    out = out_dir / f"{src.stem}.{FORMATS[fmt]['ext']}"
    args = ["ffmpeg", "-nostdin", "-v", "error", "-y", "-i", str(src), "-map", "0:a:0", "-map_metadata", "-1"]
    limits = limits or {}
    max_rate, max_bits = limits.get("max_rate") or 0, limits.get("max_bits") or 0
    if max_rate and rate > max_rate:
        # Stay in the same family when possible: 88.2k → 44.1k, 96k → 48k.
        target = 44100 if rate % 44100 == 0 and max_rate >= 44100 else max_rate
        args += ["-ar", str(target)]
    out_bits = min(bits or 16, max_bits) if max_bits else (bits or 16)
    if out_bits < (bits or 16):
        args += ["-af", "aresample=dither_method=triangular"]
    if fmt == "flac":
        args += ["-c:a", "flac", "-compression_level", q]
        if out_bits <= 16:
            args += ["-sample_fmt", "s16"]
    elif fmt == "wav":
        args += ["-c:a", "pcm_s24le" if out_bits > 16 else "pcm_s16le"]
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
