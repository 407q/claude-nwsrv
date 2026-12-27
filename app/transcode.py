"""Audio formats: what a DAP can play, and conversion with ffmpeg.

A format to write is a short spec string:
  keep            leave the file as it is
  flac:8          FLAC, compression level 0-8 (lossless either way)
  alac            Apple Lossless in .m4a
  wav / aiff      LPCM (16 or 24 bit, following the source)
  mp3:320 / v0    MP3 CBR kbps, or VBR V0
  aac:256         AAC in .m4a, kbps
  vorbis:q6       Ogg Vorbis, quality 0-10
  opus:160        Ogg Opus, kbps

What a DAP plays is a dict with one entry per playable format:
  {"flac": {"rate": 192000, "bits": 24}, "mp3": {"rate": 48000, "bits": 0}, ...}
0 means no limit, a missing format means the DAP cannot play it. In the
database an empty string stands for "everything" (nobody has said otherwise).
"""
import json
import subprocess
from pathlib import Path

from . import tags

_PCM = [44100, 48000, 88200, 96000, 176400, 192000, 384000]
# rates/bits: the limits worth offering. "encode": can be written, not only read.
FORMATS = {
    "flac": {"ext": "flac", "label": "FLAC", "lossless": True, "q": [str(i) for i in range(9)], "default": "8", "rates": _PCM, "bits": [16, 24, 32]},
    "alac": {"ext": "m4a", "label": "ALAC", "lossless": True, "q": [], "default": "", "rates": _PCM, "bits": [16, 24, 32]},
    "wav": {"ext": "wav", "label": "WAV", "lossless": True, "q": [], "default": "", "rates": _PCM, "bits": [16, 24, 32]},
    "aiff": {"ext": "aiff", "label": "AIFF", "lossless": True, "q": [], "default": "", "rates": _PCM, "bits": [16, 24, 32]},
    "dsd": {"label": "DSD", "lossless": True, "encode": False, "rates": [2822400, 5644800, 11289600], "bits": []},
    "mp3": {"ext": "mp3", "label": "MP3", "lossless": False, "q": ["128", "192", "256", "320", "v0"], "default": "320", "rates": [44100, 48000], "bits": []},
    "aac": {"ext": "m4a", "label": "AAC", "lossless": False, "q": ["128", "192", "256", "320"], "default": "256", "rates": [44100, 48000, 88200, 96000], "bits": []},
    "vorbis": {"ext": "ogg", "label": "Vorbis", "lossless": False, "q": ["q3", "q5", "q6", "q8", "q10"], "default": "q6", "rates": [44100, 48000, 88200, 96000], "bits": []},
    "opus": {"ext": "opus", "label": "Opus", "lossless": False, "q": ["96", "128", "160", "192", "256"], "default": "160", "rates": [], "bits": []},
    "ape": {"label": "APE", "lossless": True, "encode": False, "rates": _PCM, "bits": [16, 24]},
    "wavpack": {"label": "WavPack", "lossless": True, "encode": False, "rates": _PCM, "bits": [16, 24, 32]},
}
ENCODERS = [f for f, i in FORMATS.items() if i.get("encode", True)]
# The highest rate each encoder takes. Opus always runs at 48 kHz.
ENCODER_MAX = {"mp3": 48000, "aac": 96000, "vorbis": 192000, "opus": 48000}
# DSD has no PCM rate of its own: 176.4 kHz / 24 bit keeps what is audible with room to spare.
DSD_PCM_RATE = 176400

# What a file already is, from the codec name the tag reader reports.
CODEC_FORMAT = {"FLAC": "flac", "ALAC": "alac", "WAV": "wav", "AIFF": "aiff", "DSF": "dsd", "DFF": "dsd",
                "MP3": "mp3", "AAC": "aac", "VORBIS": "vorbis", "OPUS": "opus", "APE": "ape", "WV": "wavpack"}
# When a file has to become something the DAP plays and its default does not say what.
FALLBACK_LOSSLESS = ["flac", "alac", "wav", "aiff"]
FALLBACK_LOSSY = ["mp3", "aac", "vorbis", "opus"]


def parse(spec: str):
    """-> (format or 'keep', quality)"""
    spec = (spec or "keep").strip().lower()
    if spec in ("", "keep", "auto"):
        return spec or "keep", ""
    fmt, _, q = spec.partition(":")
    if fmt not in ENCODERS:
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


# ---------------------------------------------------------------- what a DAP plays

def everything() -> dict:
    return {f: {"rate": 0, "bits": 0} for f in FORMATS}


def playable(stored) -> dict:
    """The dict for a device row's `playable` column."""
    if not stored:
        return everything()
    try:
        d = json.loads(stored) if isinstance(stored, str) else stored
    except ValueError:
        return everything()
    if not isinstance(d, dict):
        return everything()
    out = {}
    for f, lim in d.items():
        if f in FORMATS:
            lim = lim if isinstance(lim, dict) else {}
            out[f] = {k: v if isinstance(v := lim.get(k), int) and v > 0 else 0 for k in ("rate", "bits")}
    return {f: out[f] for f in FORMATS if f in out}


def store_playable(d) -> str:
    """The column value for what the UI sent."""
    p = playable(d)
    return "" if p == everything() else json.dumps(p)


def from_limits(max_rate: int, max_bits: int) -> str:
    """The single limit DAPs used to have, spelled out per format."""
    p = everything()
    for f, i in FORMATS.items():
        if f != "dsd":
            p[f] = {"rate": max_rate if i["rates"] else 0, "bits": max_bits if i["bits"] else 0}
    return store_playable(p)


def plays(can: dict, fmt: str, rate=0, bits=0) -> bool:
    lim = can.get(fmt)
    return lim is not None and not (lim["rate"] and rate > lim["rate"]) and not (lim["bits"] and bits > lim["bits"])


def _fallback(default: str, lossless: bool, can: dict) -> str:
    """What to write when the file as it is would not play."""
    fmt, _ = parse(default)
    if fmt in can and (lossless or not FORMATS[fmt]["lossless"]):
        return normalize(default)
    order = FALLBACK_LOSSLESS + FALLBACK_LOSSY if lossless else FALLBACK_LOSSY + FALLBACK_LOSSLESS
    return next((normalize(f) for f in order if f in can), "keep")


def resolve(spec: str, codec: str, explicit: bool, rate=0, bits=0, can: dict | None = None, default="keep") -> str:
    """The spec to actually encode to, or 'keep' when the file can go as it is.

    - An explicit choice re-encodes lossy files of the same format (to change bitrate).
    - Automatic conversion (device default) never re-encodes into the same format,
      and never turns a lossy file into a lossless one (bigger, not better).
    - Whatever was chosen, the result is something the device plays (`can`). A file
      beyond its format's limits stays in that format, brought within them; one in
      a format the device does not play goes to its default format, or to the
      nearest it does play. With nothing playable at all, the file is left alone."""
    can = everything() if can is None else can
    fmt, _ = parse(spec)
    src = CODEC_FORMAT.get((codec or "").upper())
    if not src:
        return "keep" if fmt in ("keep", "auto") else normalize(spec)
    lossless = FORMATS[src]["lossless"]
    if fmt not in ("keep", "auto"):
        wanted = (not lossless and explicit) if fmt == src else (lossless or explicit or not FORMATS[fmt]["lossless"])
        if wanted:
            return normalize(spec) if fmt in can else _fallback(default, lossless, can)
    if plays(can, src, rate, bits):
        return "keep"
    if src in can and src in ENCODERS:
        return normalize(spec) if fmt == src else normalize(src)
    return _fallback(default, lossless, can)


def ext_for(spec: str, fallback: str) -> str:
    fmt, _ = parse(spec)
    return FORMATS[fmt]["ext"] if fmt in FORMATS else fallback


# ---------------------------------------------------------------- conversion

def fit_rate(rate: int, limit: int) -> int:
    """The highest rate within `limit` in the same family, so the resampling is a
    whole division: 88.2k → 44.1k, 96k → 48k, 352.8k → 176.4k for a limit of 192k."""
    if not limit or rate <= limit:
        return rate
    r = 44100 if rate % 11025 == 0 else 48000
    if r > limit:
        return limit
    while r * 2 <= limit:
        r *= 2
    return r


def convert(src: Path, spec: str, out_dir: Path, bits: int = 16, rate: int = 0, can: dict | None = None) -> Path:
    """Encode `src` into `out_dir`, within what the device plays, and carry its
    tags and pictures over. The caller writes its own metadata on top."""
    fmt, q = parse(spec)
    out = out_dir / f"{src.stem}.{FORMATS[fmt]['ext']}"
    args = ["ffmpeg", "-nostdin", "-v", "error", "-y", "-i", str(src), "-map", "0:a:0", "-map_metadata", "-1"]
    lim = (can or {}).get(fmt) or {"rate": 0, "bits": 0}
    bits = bits or 16
    dsd = src.suffix.lower() in (".dsf", ".dff")
    caps = [c for c in (lim["rate"], ENCODER_MAX.get(fmt, 0)) if c]
    if dsd:
        rate, bits = max(rate, DSD_PCM_RATE + 1), 24
        caps.append(DSD_PCM_RATE)
    target = fit_rate(rate, min(caps)) if caps else rate
    if fmt == "opus":
        target = 48000
    if target != rate:
        args += ["-ar", str(target)]
    out_bits = min(bits, lim["bits"] or 24, 24)
    if out_bits < bits and FORMATS[fmt]["bits"]:
        args += ["-af", "aresample=dither_method=triangular"]
    deep = out_bits > 16
    if fmt == "flac":
        args += ["-c:a", "flac", "-compression_level", q, "-sample_fmt", "s32" if deep else "s16"]
    elif fmt == "alac":
        args += ["-c:a", "alac", "-sample_fmt", "s32p" if deep else "s16p", "-movflags", "+faststart"]
    elif fmt == "wav":
        args += ["-c:a", "pcm_s24le" if deep else "pcm_s16le"]
    elif fmt == "aiff":
        args += ["-c:a", "pcm_s24be" if deep else "pcm_s16be"]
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
    tags.carry(src, out)
    return out


def catalog():
    return {k: {"label": v["label"], "q": v.get("q", []), "default": v.get("default", ""), "lossless": v["lossless"], "encode": k in ENCODERS,
                "rates": v["rates"], "bits": v["bits"]} for k, v in FORMATS.items()}
