"""The server-side library: the source of truth for audio, tags and artwork.

Every album lives in LIBRARY_DIR/<album_id>/ with its tracks as
<track_id>.<ext> plus cover.jpg (normalised, used for embedding and for the
folder image on the DAP) and thumb.jpg (grid). Tags inside the audio files
are rewritten whenever the database changes, so a transfer is a plain copy.
"""
import base64
import io
import logging
import re
import shutil
from pathlib import Path

import mutagen
from mutagen.flac import FLAC, Picture
from mutagen.id3 import APIC, ID3, ID3NoHeaderError
from mutagen.mp4 import MP4, MP4Cover
from mutagen.oggopus import OggOpus
from mutagen.oggvorbis import OggVorbis
from PIL import Image

from . import db
from .config import LIBRARY_DIR

log = logging.getLogger("dapdock.library")

AUDIO_EXT = {"flac", "mp3", "m4a", "aac", "alac", "ogg", "oga", "opus", "wav",
             "aif", "aiff", "dsf", "dff", "ape", "wv"}
IMAGE_EXT = {"jpg", "jpeg", "png", "webp", "gif", "bmp"}
COVER_NAMES = ("cover", "folder", "front", "album", "jacket")

COVER_MAX = 1000   # embedded + folder art: large enough for any DAP screen
THUMB_MAX = 480    # grid: 2x of the largest grid cell


def album_dir(album_id: str) -> Path:
    return LIBRARY_DIR / album_id


def track_path(t: dict) -> Path:
    return album_dir(t["album_id"]) / f"{t['id']}.{t['ext']}"


# ---------------------------------------------------------------- reading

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


def read_file(path: Path) -> dict:
    """Tags + technical info of an audio file, tolerant of anything."""
    info = {"title": "", "artist": "", "album": "", "albumartist": "", "year": "",
            "genre": "", "track": 0, "disc": 1, "duration": 0.0, "codec": "",
            "sample_rate": 0, "bits": 0, "channels": 0}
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
        track=_num(_first(t, "tracknumber", "track")), disc=_num(_first(t, "discnumber", "disc")) or 1,
    )
    i = f.info
    info["duration"] = float(getattr(i, "length", 0) or 0)
    info["sample_rate"] = int(getattr(i, "sample_rate", 0) or 0)
    info["bits"] = int(getattr(i, "bits_per_sample", 0) or 0)
    info["channels"] = int(getattr(i, "channels", 0) or 0)
    info["codec"] = type(f).__name__.replace("Easy", "").replace("MP4", "AAC").upper()
    if info["codec"] == "AAC" and "alac" in str(getattr(i, "codec", "")).lower():
        info["codec"] = "ALAC"
    if info["codec"] in ("OGGVORBIS",):
        info["codec"] = "VORBIS"
    if info["codec"] == "OGGOPUS":
        info["codec"] = "OPUS"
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


# ---------------------------------------------------------------- artwork

def _normalise(data: bytes) -> Image.Image:
    img = Image.open(io.BytesIO(data))
    img.load()
    if img.mode not in ("RGB", "L"):
        bg = Image.new("RGB", img.size, (255, 255, 255))
        rgba = img.convert("RGBA")
        bg.paste(rgba, mask=rgba.split()[-1])
        img = bg
    return img.convert("RGB")


def _save_cover(img: Image.Image, path: Path, size=COVER_MAX):
    c = img.copy()
    c.thumbnail((size, size), Image.LANCZOS)
    # Baseline (non-progressive) JPEG: some DAP firmwares cannot decode progressive.
    c.save(path, "JPEG", quality=90 if size == COVER_MAX else 85, progressive=False, optimize=True)


def set_art(album_id: str, data: bytes):
    """Normalise any image into cover.jpg + thumb.jpg and re-embed."""
    img = _normalise(data)
    d = album_dir(album_id)
    d.mkdir(parents=True, exist_ok=True)
    _save_cover(img, d / "cover.jpg")
    _save_cover(img, d / "thumb.jpg", THUMB_MAX)
    db.x("UPDATE albums SET has_art = 1, art_rev = art_rev + 1, updated_at = ? WHERE id = ?",
         (db.now(), album_id))
    write_album_tags(album_id)


def clear_art(album_id: str):
    for n in ("cover.jpg", "thumb.jpg"):
        (album_dir(album_id) / n).unlink(missing_ok=True)
    db.x("UPDATE albums SET has_art = 0, art_rev = art_rev + 1, updated_at = ? WHERE id = ?",
         (db.now(), album_id))
    write_album_tags(album_id)


def track_art_path(t: dict) -> Path:
    return album_dir(t["album_id"]) / f"art-{t['id']}.jpg"


def set_track_art(track_id: str, data: bytes | None):
    """Per-track artwork that overrides the album's (e.g. singles collections)."""
    t = db.one("SELECT * FROM tracks WHERE id = ?", (track_id,))
    if not t:
        return
    if data:
        _save_cover(_normalise(data), track_art_path(t))
    else:
        track_art_path(t).unlink(missing_ok=True)
    db.x("UPDATE tracks SET has_art = ? WHERE id = ?", (1 if data else 0, track_id))
    db.x("UPDATE albums SET art_rev = art_rev + 1, updated_at = ? WHERE id = ?", (db.now(), t["album_id"]))
    write_album_tags(t["album_id"])


# ---------------------------------------------------------------- writing

def _effective(album: dict, t: dict, disctotal: int, tracktotal: int) -> dict:
    return {
        "title": t["title"], "artist": t["artist"] or album["albumartist"],
        "album": album["title"], "albumartist": album["albumartist"],
        "date": album["year"], "genre": album["genre"],
        "tracknumber": str(t["track"]) if t["track"] else "",
        "tracktotal": str(tracktotal), "discnumber": str(t["disc"]),
        "disctotal": str(disctotal),
    }


def _write_tags(path: Path, tags: dict, art: bytes | None):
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
        if isinstance(f, FLAC):
            f.clear_pictures()
            if art:
                p = Picture()
                p.type, p.mime, p.data = 3, "image/jpeg", art
                f.add_picture(p)
        else:
            f.tags.pop("metadata_block_picture", None)
            if art:
                p = Picture()
                p.type, p.mime, p.data = 3, "image/jpeg", art
                f.tags["metadata_block_picture"] = [base64.b64encode(p.write()).decode()]
        f.save()
        return
    if isinstance(f, MP4):
        if f.tags is None:
            f.add_tags()
        m = {"title": "\xa9nam", "artist": "\xa9ART", "album": "\xa9alb",
             "albumartist": "aART", "date": "\xa9day", "genre": "\xa9gen"}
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
    # Everything ID3-based: MP3, WAV, AIFF, DSF.
    from mutagen.id3 import TALB, TCON, TDRC, TIT2, TPE1, TPE2, TPOS, TRCK
    try:
        id3 = f.tags if isinstance(getattr(f, "tags", None), ID3) else None
        if id3 is None:
            if hasattr(f, "add_tags"):
                try:
                    f.add_tags()
                except Exception:
                    pass
            id3 = f.tags if isinstance(getattr(f, "tags", None), ID3) else ID3()
    except ID3NoHeaderError:
        id3 = ID3()
    frames = {TIT2: tags["title"], TPE1: tags["artist"], TALB: tags["album"],
              TPE2: tags["albumartist"], TDRC: tags["date"], TCON: tags["genre"],
              TRCK: f"{tags['tracknumber']}/{tags['tracktotal']}" if tags["tracknumber"] else "",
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


def write_album_tags(album_id: str):
    album = db.one("SELECT * FROM albums WHERE id = ?", (album_id,))
    if not album:
        return
    tracks = db.q("SELECT * FROM tracks WHERE album_id = ?", (album_id,))
    disctotal = max((t["disc"] for t in tracks), default=1)
    art_file = album_dir(album_id) / "cover.jpg"
    art = art_file.read_bytes() if album["has_art"] and art_file.exists() else None
    for t in tracks:
        tt = sum(1 for o in tracks if o["disc"] == t["disc"])
        own = track_art_path(t)
        a = own.read_bytes() if t.get("has_art") and own.exists() else art
        try:
            _write_tags(track_path(t), _effective(album, t, disctotal, tt), a)
        except Exception as e:
            log.warning("tag write failed for %s: %s", t["id"], e)


# ---------------------------------------------------------------- ingest

def _album_key(title, artist):
    return (title.strip().casefold(), artist.strip().casefold())


def find_or_create_album(title: str, artist: str, year="", genre="", source="upload", mbid=""):
    for a in db.q("SELECT * FROM albums"):
        if title and _album_key(a["title"], a["albumartist"]) == _album_key(title, artist):
            return a["id"], False
    aid = db.new_id()
    db.x("""INSERT INTO albums (id, title, albumartist, year, genre, source, mbid,
            created_at, updated_at) VALUES (?,?,?,?,?,?,?,?,?)""",
         (aid, title, artist, year, genre, source, mbid, db.now(), db.now()))
    album_dir(aid).mkdir(parents=True, exist_ok=True)
    return aid, True


def add_track_file(album_id: str, src: Path, meta: dict, move=True) -> str:
    ext = src.suffix.lower().lstrip(".")
    tid = db.new_id()
    dst = album_dir(album_id) / f"{tid}.{ext}"
    dst.parent.mkdir(parents=True, exist_ok=True)
    (shutil.move if move else shutil.copy2)(str(src), str(dst))
    db.x("""INSERT INTO tracks (id, album_id, disc, track, title, artist, duration, ext, codec,
            sample_rate, bits, channels, size) VALUES (?,?,?,?,?,?,?,?,?,?,?,?,?)""",
         (tid, album_id, meta.get("disc") or 1, meta.get("track") or 0, meta.get("title", ""),
          meta.get("artist", ""), meta.get("duration", 0), ext, meta.get("codec", ""),
          meta.get("sample_rate", 0), meta.get("bits", 0), meta.get("channels", 0),
          dst.stat().st_size))
    return tid


def ingest(files: list[tuple[str, Path]]) -> list[str]:
    """files: (client-side relative path, temp file). Returns touched album ids."""
    audio, images = [], []
    for name, tmp in files:
        ext = Path(name).suffix.lower().lstrip(".")
        if ext in AUDIO_EXT:
            audio.append((name, tmp))
        elif ext in IMAGE_EXT:
            images.append((name, tmp))
    groups: dict[tuple, list] = {}
    for name, tmp in audio:
        m = read_file(tmp)
        stem = Path(name).stem
        if not m["title"]:
            # "03 - Title" / "03 Title" -> track 3, "Title"
            mm = re.match(r"^\s*(\d{1,3})[\s.\-_]+(.+)$", stem)
            m["title"] = mm.group(2) if mm else stem
            m["track"] = m["track"] or (int(mm.group(1)) if mm else 0)
        folder = str(Path(name).parent) if "/" in name else ""
        album = m["album"] or (Path(folder).name if folder else "") or m["title"]
        artist = m["albumartist"] or m["artist"]
        groups.setdefault(_album_key(album, artist), []).append((name, tmp, m, album, artist, folder))
    touched = []
    for items in groups.values():
        _, _, m0, album, artist, folder = items[0]
        aid, created = find_or_create_album(album, artist, m0["year"], m0["genre"])
        existing = {(t["disc"], t["track"], t["title"].casefold())
                    for t in db.q("SELECT disc, track, title FROM tracks WHERE album_id = ?", (aid,))}
        art = None
        for name, tmp, m, *_ in sorted(items, key=lambda i: (i[2]["disc"], i[2]["track"], i[0])):
            if (m["disc"], m["track"], m["title"].casefold()) in existing:
                continue
            art = art or embedded_art(tmp)
            meta = dict(m)
            if meta["artist"] == artist:
                meta["artist"] = ""   # inherit from album artist
            add_track_file(aid, tmp, meta)
        # Number tracks that had no number, in upload order.
        tracks = db.q("SELECT id, track FROM tracks WHERE album_id = ? ORDER BY disc, track, rowid", (aid,))
        if any(t["track"] == 0 for t in tracks):
            used = max((t["track"] for t in tracks), default=0)
            for t in tracks:
                if t["track"] == 0:
                    used += 1
                    db.x("UPDATE tracks SET track = ? WHERE id = ?", (used, t["id"]))
        alb = db.one("SELECT has_art FROM albums WHERE id = ?", (aid,))
        if not alb["has_art"]:
            folder_imgs = [(n, t) for n, t in images if not folder or n.startswith(folder + "/")]
            folder_imgs.sort(key=lambda it: (not any(c in Path(it[0]).stem.lower() for c in COVER_NAMES), it[0]))
            data = folder_imgs[0][1].read_bytes() if folder_imgs else art
            if data:
                try:
                    set_art(aid, data)
                except Exception as e:
                    log.warning("art failed: %s", e)
        db.x("UPDATE albums SET updated_at = ? WHERE id = ?", (db.now(), aid))
        write_album_tags(aid)
        touched.append(aid)
    return touched


def delete_album(album_id: str):
    db.x("DELETE FROM albums WHERE id = ?", (album_id,))
    shutil.rmtree(album_dir(album_id), ignore_errors=True)


def delete_track(track_id: str):
    t = db.one("SELECT * FROM tracks WHERE id = ?", (track_id,))
    if not t:
        return
    track_path(t).unlink(missing_ok=True)
    track_art_path(t).unlink(missing_ok=True)
    db.x("DELETE FROM tracks WHERE id = ?", (track_id,))
    db.x("UPDATE albums SET updated_at = ? WHERE id = ?", (db.now(), t["album_id"]))
    write_album_tags(t["album_id"])


# ---------------------------------------------------------------- paths

_ILLEGAL = re.compile(r'[\x00-\x1f<>:"/\\|?*]')


def safe_segment(s: str, limit=120) -> str:
    s = _ILLEGAL.sub("_", str(s)).strip().rstrip(". ")
    return (s[:limit].rstrip(". ") or "_")


class _Fmt(dict):
    def __missing__(self, key):
        return ""


def render_paths(device: dict, album: dict, tracks: list[dict]) -> dict[str, str]:
    """track_id -> path relative to the volume root (POSIX separators)."""
    disctotal = max((t["disc"] for t in tracks), default=1)
    root = [safe_segment(p) for p in (device.get("music_root") or "").split("/") if p.strip()]
    out = {}
    for t in tracks:
        vals = _Fmt(
            albumartist=safe_segment(album["albumartist"] or t["artist"] or "Unknown Artist"),
            artist=safe_segment(t["artist"] or album["albumartist"] or "Unknown Artist"),
            album=safe_segment(album["title"] or "Unknown Album"),
            title=safe_segment(t["title"] or f"Track {t['track']}"),
            year=album["year"] or "", genre=safe_segment(album["genre"]) if album["genre"] else "",
            disc=t["disc"], disctotal=disctotal, track=t["track"],
            discprefix=f"{t['disc']}-" if disctotal > 1 else "",
        )
        try:
            rendered = (device.get("path_template") or "{title}").format_map(vals)
        except (ValueError, KeyError, IndexError, AttributeError):
            rendered = "{album}/{track:02} {title}".format_map(vals)
        parts = [safe_segment(p) for p in rendered.split("/") if p.strip()]
        out[t["id"]] = "/".join(root + parts) + f".{t['ext']}"
    # Collisions (e.g. template without track number) get a numeric suffix.
    seen = {}
    for tid, p in out.items():
        if p in seen:
            stem, ext = p.rsplit(".", 1)
            n = 2
            while f"{stem} ({n}).{ext}" in seen:
                n += 1
            p = f"{stem} ({n}).{ext}"
            out[tid] = p
        seen[p] = tid
    return out
