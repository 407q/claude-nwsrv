"""Read and write audio tags (and embedded artwork) with mutagen.

One flat dict describes a track everywhere in the app:
title, artist, album, albumartist, year, genre, composer, track, disc,
plus technical fields read from the stream.
"""
import base64
import logging
import re
from pathlib import Path

import mutagen
from mutagen.flac import FLAC, Picture
from mutagen.id3 import ID3, ID3NoHeaderError
from mutagen.mp4 import MP4, MP4Cover
from mutagen.oggopus import OggOpus
from mutagen.oggvorbis import OggVorbis

log = logging.getLogger("dapdock.tags")

AUDIO_EXT = {"flac", "mp3", "m4a", "aac", "alac", "ogg", "oga", "opus", "wav",
             "aif", "aiff", "dsf", "dff", "ape", "wv"}
IMAGE_EXT = {"jpg", "jpeg", "png", "webp", "gif", "bmp"}


def is_audio(name) -> bool:
    return Path(str(name)).suffix.lower().lstrip(".") in AUDIO_EXT


def _first(tags, *keys):
    if not tags:
        return ""
    for k in keys:
        try:
            v = tags.get(k)
        except Exception:
            v = None
        if v:
            v = v[0] if isinstance(v, list) else v
            return str(v).strip()
    return ""


def _num(s: str) -> int:
    m = re.match(r"\s*(\d+)", s or "")
    return int(m.group(1)) if m else 0


def read(path: Path) -> dict:
    info = {"title": "", "artist": "", "album": "", "albumartist": "", "year": "",
            "genre": "", "composer": "", "track": 0, "disc": 1, "duration": 0.0,
            "codec": Path(path).suffix.lstrip(".").upper(), "sample_rate": 0, "bits": 0,
            "channels": 0, "bitrate": 0}
    try:
        f = mutagen.File(path, easy=True)
    except Exception:
        f = None
    if f is None:
        return info
    t = f.tags
    info.update(
        title=_first(t, "title"), artist=_first(t, "artist"), album=_first(t, "album"),
        albumartist=_first(t, "albumartist", "album artist", "album_artist"),
        year=_first(t, "date", "year", "originaldate")[:4], genre=_first(t, "genre"),
        composer=_first(t, "composer"),
        track=_num(_first(t, "tracknumber", "track")), disc=_num(_first(t, "discnumber", "disc")) or 1,
    )
    i = f.info
    info["duration"] = float(getattr(i, "length", 0) or 0)
    info["sample_rate"] = int(getattr(i, "sample_rate", 0) or 0)
    info["bits"] = int(getattr(i, "bits_per_sample", 0) or 0)
    info["channels"] = int(getattr(i, "channels", 0) or 0)
    info["bitrate"] = int(getattr(i, "bitrate", 0) or 0)
    name = type(f).__name__.replace("Easy", "")
    codec = {"MP4": "AAC", "OggVorbis": "VORBIS", "OggOpus": "OPUS", "MP3": "MP3",
             "FLAC": "FLAC", "WAVE": "WAV", "AIFF": "AIFF", "DSF": "DSF", "DSDIFF": "DFF",
             "MonkeysAudio": "APE", "WavPack": "WV"}.get(name, name.upper())
    if codec == "AAC" and "alac" in str(getattr(i, "codec", "")).lower():
        codec = "ALAC"
    info["codec"] = codec
    return info


def embedded_art(path: Path) -> bytes | None:
    try:
        f = mutagen.File(path)
    except Exception:
        return None
    if f is None:
        return None
    if isinstance(f, FLAC) and f.pictures:
        front = [p for p in f.pictures if p.type == 3] or f.pictures
        return front[0].data
    if isinstance(f, MP4) and f.tags and f.tags.get("covr"):
        return bytes(f.tags["covr"][0])
    tags = getattr(f, "tags", None)
    if tags is not None and hasattr(tags, "getall"):
        pics = tags.getall("APIC")
        if pics:
            return pics[0].data
    if isinstance(f, (OggVorbis, OggOpus)) and f.tags:
        for b64 in f.tags.get("metadata_block_picture", []):
            try:
                return Picture(base64.b64decode(b64)).data
            except Exception:
                pass
    return None


def write(path: Path, t: dict, art: bytes | None, tracktotal=0, disctotal=1):
    """Write the flat dict `t` (title, artist, album, albumartist, year, genre,
    composer, track, disc) and the artwork (None removes it)."""
    tags = {
        "title": t.get("title", ""), "artist": t.get("artist", ""), "album": t.get("album", ""),
        "albumartist": t.get("albumartist", ""), "date": t.get("year", ""),
        "genre": t.get("genre", ""), "composer": t.get("composer", ""),
        "tracknumber": str(t["track"]) if t.get("track") else "",
        "tracktotal": str(tracktotal) if tracktotal else "",
        "discnumber": str(t.get("disc") or 1), "disctotal": str(disctotal or 1),
    }
    f = mutagen.File(path)
    if f is None:
        return
    if isinstance(f, (FLAC, OggVorbis, OggOpus)):
        if f.tags is None:
            f.add_tags()
        for k, v in tags.items():
            if v:
                f.tags[k] = [v]
            elif k in f.tags:
                del f.tags[k]
        pic = None
        if art:
            pic = Picture()
            pic.type, pic.mime, pic.data = 3, "image/jpeg", art
        if isinstance(f, FLAC):
            f.clear_pictures()
            if pic:
                f.add_picture(pic)
        else:
            f.tags.pop("metadata_block_picture", None)
            if pic:
                f.tags["metadata_block_picture"] = [base64.b64encode(pic.write()).decode()]
        f.save()
        return
    if isinstance(f, MP4):
        if f.tags is None:
            f.add_tags()
        m = {"title": "\xa9nam", "artist": "\xa9ART", "album": "\xa9alb", "albumartist": "aART",
             "date": "\xa9day", "genre": "\xa9gen", "composer": "\xa9wrt"}
        for k, atom in m.items():
            if tags[k]:
                f.tags[atom] = [tags[k]]
            else:
                f.tags.pop(atom, None)
        f.tags["trkn"] = [(int(tags["tracknumber"] or 0), int(tags["tracktotal"] or 0))]
        f.tags["disk"] = [(int(tags["discnumber"] or 1), int(tags["disctotal"] or 1))]
        if art:
            f.tags["covr"] = [MP4Cover(art, imageformat=MP4Cover.FORMAT_JPEG)]
        else:
            f.tags.pop("covr", None)
        f.save()
        return
    # ID3: MP3, WAV, AIFF, DSF.
    from mutagen.id3 import APIC, TALB, TCOM, TCON, TDRC, TIT2, TPE1, TPE2, TPOS, TRCK
    try:
        id3 = f.tags if isinstance(getattr(f, "tags", None), ID3) else None
        if id3 is None:
            try:
                f.add_tags()
            except Exception:
                pass
            id3 = f.tags if isinstance(getattr(f, "tags", None), ID3) else ID3()
    except ID3NoHeaderError:
        id3 = ID3()
    frames = {TIT2: tags["title"], TPE1: tags["artist"], TALB: tags["album"],
              TPE2: tags["albumartist"], TDRC: tags["date"], TCON: tags["genre"],
              TCOM: tags["composer"],
              TRCK: f"{tags['tracknumber']}/{tags['tracktotal']}".rstrip("/") if tags["tracknumber"] else "",
              TPOS: f"{tags['discnumber']}/{tags['disctotal']}"}
    for cls, val in frames.items():
        id3.delall(cls.__name__)
        if val:
            id3.add(cls(encoding=3, text=[val]))
    id3.delall("APIC")
    if art:
        id3.add(APIC(encoding=3, mime="image/jpeg", type=3, desc="Cover", data=art))
    if f.tags is id3:
        f.save()
    else:
        id3.save(path)
