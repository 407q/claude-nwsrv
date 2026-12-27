"""Read and write audio tags (and embedded artwork) with mutagen.

One flat dict describes a track everywhere in the app:
title, artist, album, albumartist, year, genre, composer, track, disc,
plus technical fields read from the stream. How each container spells them is in tagmap.py.
"""
import logging
import re
from pathlib import Path

import mutagen
from mutagen.id3 import ID3

from . import tagmap

log = logging.getLogger("dapdock.tags")

AUDIO_EXT = {"flac", "mp3", "m4a", "aac", "alac", "ogg", "oga", "opus", "wav",
             "aif", "aiff", "dsf", "dff", "ape", "wv"}
IMAGE_EXT = {"jpg", "jpeg", "png", "webp", "gif", "bmp"}
CODECS = {"MP4": "AAC", "OggVorbis": "VORBIS", "OggOpus": "OPUS", "WAVE": "WAV", "DSDIFF": "DFF",
          "MonkeysAudio": "APE", "WavPack": "WV"}


def is_audio(name) -> bool:
    return Path(str(name)).suffix.lower().lstrip(".") in AUDIO_EXT


def _open(path: Path):
    """-> (mutagen file, its tags). Raw AAC has no tag support of its own, but may start with ID3."""
    f = mutagen.File(path)
    if f is None:
        return None, None
    t = f.tags
    if t is None and type(f).__name__ == "AAC":
        try:
            t = ID3(path)
        except Exception:
            t = None
    return f, t


def _all(path: Path, f, t) -> dict[str, list[str]]:
    """Every text tag under its common name. A WAV's INFO chunk fills what ID3 does not say."""
    out = tagmap.get(t)
    if type(f).__name__ == "WAVE":
        out = {**tagmap.get_info(path), **out}
    return out


def _first(tags: dict, *names) -> str:
    return next((tags[n][0].strip() for n in names if tags.get(n)), "")


def _num(s: str) -> int:
    m = re.match(r"\s*(\d+)", s or "")
    return int(m.group(1)) if m else 0


def read(path: Path) -> dict:
    info = {"title": "", "artist": "", "album": "", "albumartist": "", "year": "",
            "genre": "", "composer": "", "track": 0, "disc": 1, "duration": 0.0,
            "codec": Path(path).suffix.lstrip(".").upper(), "sample_rate": 0, "bits": 0,
            "channels": 0, "bitrate": 0, "gain": None, "album_gain": None}
    try:
        f, raw = _open(path)
    except Exception:
        f = None
    if f is None:
        return info
    t = _all(path, f, raw)
    info.update(
        title=_first(t, "TITLE"), artist=_first(t, "ARTIST"), album=_first(t, "ALBUM"),
        albumartist=_first(t, "ALBUMARTIST", "ALBUM ARTIST", "ALBUM_ARTIST"),
        year=_first(t, "DATE", "YEAR", "ORIGINALDATE")[:4], genre=_first(t, "GENRE"),
        composer=_first(t, "COMPOSER"),
        track=_num(_first(t, "TRACKNUMBER", "TRACK")), disc=_num(_first(t, "DISCNUMBER", "DISC")) or 1,
    )
    info["gain"], info["album_gain"] = tagmap.gain(t, "TRACK"), tagmap.gain(t, "ALBUM")
    i = f.info
    info["duration"] = float(getattr(i, "length", 0) or 0)
    info["sample_rate"] = int(getattr(i, "sample_rate", 0) or 0)
    info["bits"] = int(getattr(i, "bits_per_sample", 0) or 0)
    info["channels"] = int(getattr(i, "channels", 0) or 0)
    info["bitrate"] = int(getattr(i, "bitrate", 0) or 0)
    name = type(f).__name__
    codec = CODECS.get(name, name.upper())
    if codec == "AAC" and "alac" in str(getattr(i, "codec", "")).lower():
        codec = "ALAC"
    info["codec"] = codec
    return info


def embedded_art(path: Path) -> bytes | None:
    try:
        f, t = _open(path)
    except Exception:
        return None
    return tagmap.split_cover(tagmap.pictures(f, t))[0] if f is not None else None


def _writable(path: Path, f, t):
    if t is not None:
        return t
    if type(f).__name__ == "AAC":
        return ID3()
    f.add_tags()
    return f.tags


def _save(path: Path, f, t):
    if f.tags is t:
        f.save()
    else:
        t.save(path)
    if type(f).__name__ == "WAVE":
        tagmap.sync_info(path, tagmap.get(t))


def write(path: Path, t: dict, art: bytes | None, tracktotal=0, disctotal=1):
    """Write the flat dict `t` (title, artist, album, albumartist, year, genre,
    composer, track, disc) and the cover (None removes it). Everything else in the
    file stays: other tags, other pictures, and also what the flat dict cannot
    show of these fields (a full date, a second artist) while the part it shows
    is unchanged."""
    f, raw = _open(path)
    if f is None:
        return
    raw = _writable(path, f, raw)
    now = _all(path, f, raw)
    want = {
        "TITLE": t.get("title", ""), "ARTIST": t.get("artist", ""), "ALBUM": t.get("album", ""),
        "ALBUMARTIST": t.get("albumartist", ""), "DATE": t.get("year", ""),
        "GENRE": t.get("genre", ""), "COMPOSER": t.get("composer", ""),
        "TRACKNUMBER": str(t["track"]) if t.get("track") else "",
        "TRACKTOTAL": str(tracktotal) if tracktotal else "",
        "DISCNUMBER": str(t.get("disc") or 1), "DISCTOTAL": str(disctotal or 1),
    }
    if type(f).__name__ == "WAVE":
        have = tagmap.get(raw)       # what only INFO had goes to ID3 too
        tagmap.put(raw, {k: v for k, v in now.items() if k not in want and k not in have})
    new = {}
    for k, v in want.items():
        v = str(v or "").strip()
        shown = _first(now, k)
        if v and (shown[:4] if k == "DATE" else shown) == v:
            new[k] = now[k]
        else:
            new[k] = [v] if v else []
            # Other spellings of the same field would now disagree.
            for alias in {"ALBUMARTIST": ("ALBUM ARTIST", "ALBUM_ARTIST"), "DATE": ("YEAR",)}.get(k, ()):
                if alias in now:
                    new[alias] = []
    tagmap.put(raw, new)
    _, rest = tagmap.split_cover(tagmap.pictures(f, raw))
    tagmap.set_pictures(f, raw, art, rest)
    _save(path, f, raw)


def write_gain(path: Path, gain: float, peak: float, album_gain: float, album_peak: float):
    """ReplayGain, in the form the container uses. Nothing else in the file changes."""
    f, t = _open(path)
    if f is None:
        raise RuntimeError(f"cannot read {path.name}")
    t = _writable(path, f, t)
    tagmap.put(t, tagmap.gain_tags(gain, peak, album_gain, album_peak, opus=type(f).__name__ == "OggOpus"))
    _save(path, f, t)


LOSSLESS = {"FLAC", "ALAC", "WAV", "AIFF", "APE", "WV"}


def carry(src: Path, dst: Path):
    """Copy every tag and picture of `src` onto `dst`, a conversion of it."""
    f, t = _open(src)
    g, u = _open(dst)
    if f is None or g is None:
        return
    a, b = read(src), read(dst)
    exact = {a["codec"], b["codec"]} <= LOSSLESS and (a["sample_rate"], a["bits"]) == (b["sample_rate"], b["bits"])
    u = _writable(dst, g, u)
    tagmap.put(u, tagmap.for_conversion(_all(src, f, t), exact=exact,
                                        from_opus=a["codec"] == "OPUS", to_opus=b["codec"] == "OPUS"))
    cover, rest = tagmap.split_cover(tagmap.pictures(f, t))
    tagmap.set_pictures(g, u, cover, rest)
    _save(dst, g, u)
