"""Index of what is on each DAP, read from its files.

The files on the DAP are the source of truth. A scan walks the volume, reads
tags of new or changed files (size + mtime), groups tracks into albums by
(album artist, album), and reads .m3u/.m3u8 playlists. The index lets the UI
browse a DAP that is not connected; editing always goes to the files.
"""
import logging
import os
import posixpath
import re
from collections import Counter
from pathlib import Path
from urllib.parse import unquote

from . import art, db, tags

log = logging.getLogger("dapdock.index")

SKIP_DIRS = {"system volume information", "lost.dir", "$recycle.bin", "android",
             "recycler", "found.000", "dcim"}
COVER_NAMES = ("cover", "folder", "front", "album", "jacket")
PLAYLIST_EXT = (".m3u", ".m3u8")


def album_key(albumartist: str, title: str, folder: str = "") -> str:
    """Albums group by (album artist, title). Without an album artist tag
    (typical for compilations) they group by (folder, title) instead, so a
    various-artists album does not split into one album per artist."""
    if albumartist.strip():
        return f"{albumartist.strip().casefold()}\x1f{title.strip().casefold()}"
    return f"\x1e{folder.strip().casefold()}\x1f{title.strip().casefold()}"


def artist_label(albumartist: str, artists, style: str = "various") -> str:
    """What to show as an album's artist when the tag may be missing."""
    if albumartist:
        return albumartist
    names = [a for a in dict.fromkeys(artists) if a]
    if not names:
        return ""
    if len(names) == 1:
        return names[0]
    if style == "names":
        return "、".join(names[:2]) + (f"、他{len(names) - 2}名" if len(names) > 2 else "")
    return "Various Artists"


_ARTIST_SPLIT = re.compile(r"\s+(?:feat\.?|ft\.|featuring|with)\s+|\s*[;；、／]\s*|\s+/\s+|\s+(?:×|x)\s+", re.I)


def split_artists(name: str) -> list[str]:
    """The people named in one artist tag: "A feat. B" → A, B. Only separators that
    cannot be part of a name are used: "Simon & Garfunkel" or "Earth, Wind & Fire" stay whole."""
    return [p.strip() for p in _ARTIST_SPLIT.split(name or "") if p.strip()]


def path_artist(albumartist: str, artists) -> str:
    """Folder name for the album artist: compilations go under Various Artists."""
    names = [a for a in dict.fromkeys(artists) if a]
    return albumartist or (names[0] if len(names) == 1 else "Various Artists" if names else "")


def _title_from_name(rel: str):
    stem = Path(rel).stem
    m = re.match(r"^\s*(\d{1,3})[\s.\-_]+(.+)$", stem)
    return (m.group(2), int(m.group(1))) if m else (stem, 0)


def ensure_album(device_id: str, title: str, albumartist: str, year="", genre="", folder="") -> str:
    key = album_key(albumartist, title, folder)
    row = db.one("SELECT id, year, genre FROM albums WHERE device_id = ? AND key = ?", (device_id, key))
    if row:
        if (year and not row["year"]) or (genre and not row["genre"]):
            db.x("UPDATE albums SET year = COALESCE(NULLIF(year, ''), ?), genre = COALESCE(NULLIF(genre, ''), ?) WHERE id = ?",
                 (year, genre, row["id"]))
        return row["id"]
    aid = db.new_id()
    db.x("""INSERT INTO albums (id, device_id, key, title, albumartist, year, genre, added_at, updated_at)
            VALUES (?,?,?,?,?,?,?,?,?)""", (aid, device_id, key, title, albumartist, year, genre, db.now(), db.now()))
    return aid


def index_file(device_id: str, mp: Path, rel: str) -> str:
    """(Re)read one file on the device into the index. Returns the track id."""
    p = mp / rel
    info = tags.read(p)
    if not info["title"]:
        info["title"], n = _title_from_name(rel)
        info["track"] = info["track"] or n
    folder = posixpath.dirname(rel)
    album_title = info["album"] or posixpath.basename(folder) or info["title"]
    albumartist = info["albumartist"]
    album_id = ensure_album(device_id, album_title, albumartist, info["year"], info["genre"], folder)
    art_key = art.put_safe(tags.embedded_art(p))
    artist = "" if albumartist and info["artist"] == albumartist else info["artist"]
    st = p.stat()
    row = db.one("SELECT id FROM tracks WHERE device_id = ? AND path = ?", (device_id, rel))
    vals = (album_id, info["disc"], info["track"], info["title"], artist, info["composer"],
            info["duration"], info["codec"], info["sample_rate"], info["bits"], info["channels"],
            info["bitrate"], st.st_size, st.st_mtime, art_key, info["gain"], info["album_gain"])
    if row:
        db.x("""UPDATE tracks SET album_id=?, disc=?, track=?, title=?, artist=?, composer=?, duration=?,
                codec=?, sample_rate=?, bits=?, channels=?, bitrate=?, size=?, mtime=?, art=?, gain=?, album_gain=? WHERE id = ?""",
             (*vals, row["id"]))
        return row["id"]
    tid = db.new_id()
    db.x("""INSERT INTO tracks (album_id, disc, track, title, artist, composer, duration, codec,
            sample_rate, bits, channels, bitrate, size, mtime, art, gain, album_gain, id, device_id, path)
            VALUES (?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?)""", (*vals, tid, device_id, rel))
    return tid


def folder_cover(mp: Path, rel_dir: str) -> str:
    d = mp / rel_dir
    try:
        imgs = [e for e in os.scandir(d) if e.is_file()
                and Path(e.name).suffix.lower().lstrip(".") in tags.IMAGE_EXT and not e.name.startswith(".")]
    except OSError:
        return ""
    imgs.sort(key=lambda e: (not any(c in e.name.lower() for c in COVER_NAMES), e.name))
    for e in imgs[:1]:
        try:
            return art.put(Path(e.path).read_bytes())
        except Exception:
            return ""
    return ""


def finalize_albums(device_id: str, mp: Path | None, album_ids=None):
    """Drop empty albums and pick each album's artwork."""
    rows = db.q("SELECT * FROM albums WHERE device_id = ?", (device_id,))
    for a in rows:
        if album_ids is not None and a["id"] not in album_ids:
            continue
        tr = db.q("SELECT path, art FROM tracks WHERE album_id = ?", (a["id"],))
        if not tr:
            db.x("DELETE FROM albums WHERE id = ?", (a["id"],))
            continue
        keys = Counter(t["art"] for t in tr if t["art"])
        key = keys.most_common(1)[0][0] if keys else ""
        if not key and mp:
            key = folder_cover(mp, posixpath.dirname(tr[0]["path"]))
        if key != a["art"]:
            db.x("UPDATE albums SET art = ? WHERE id = ?", (key, a["id"]))


def _walk(mp: Path):
    audio, lists = [], []
    for root, dirs, files in os.walk(mp):
        dirs[:] = [d for d in dirs if not d.startswith(".") and d.lower() not in SKIP_DIRS]
        base = os.path.relpath(root, mp)
        for f in files:
            if f.startswith(".") or f.endswith(".part"):
                continue
            rel = f if base == "." else f"{base}/{f}".replace(os.sep, "/")
            if tags.is_audio(f):
                audio.append(rel)
            elif f.lower().endswith(PLAYLIST_EXT):
                lists.append(rel)
    return sorted(audio), sorted(lists)


def scan(device_id: str, mp: Path, job=None):
    audio, lists = _walk(mp)
    known = {r["path"]: r for r in db.q("SELECT path, size, mtime FROM tracks WHERE device_id = ?", (device_id,))}
    present = set(audio)
    for i, rel in enumerate(audio):
        if job and i % 20 == 0:
            job.progress(i / max(1, len(audio)) * 0.95, f"{i}/{len(audio)}")
        r = known.get(rel)
        try:
            st = (mp / rel).stat()
        except OSError:
            present.discard(rel)
            continue
        if r and r["size"] == st.st_size and abs(r["mtime"] - st.st_mtime) < 2.5:
            continue
        try:
            index_file(device_id, mp, rel)
        except Exception as e:
            log.warning("index %s failed: %s", rel, e)
    gone = [p for p in known if p not in present]
    for p in gone:
        db.x("DELETE FROM tracks WHERE device_id = ? AND path = ?", (device_id, p))
    finalize_albums(device_id, mp)
    scan_playlists(device_id, mp, lists)
    db.x("UPDATE devices SET scanned_at = ? WHERE id = ?", (db.now(), device_id))


# ---------------------------------------------------------------- playlists

def _decode(data: bytes) -> str:
    for enc in ("utf-8-sig", "cp932", "latin-1"):
        try:
            return data.decode(enc)
        except UnicodeDecodeError:
            continue
    return data.decode("utf-8", "replace")


def parse_playlist(data: bytes) -> list[str]:
    return [ln.strip() for ln in _decode(data).splitlines() if ln.strip() and not ln.startswith("#")]


def resolve(pl_rel: str, raw: str, path_map: dict):
    r = raw.strip()
    if r.lower().startswith("file://"):
        r = unquote(r[7:])
    r = r.replace("\\", "/")
    if re.match(r"^[A-Za-z]:/", r):
        r = r[3:]
    elif r.startswith("/"):
        r = r.lstrip("/")
    else:
        r = posixpath.normpath(posixpath.join(posixpath.dirname(pl_rel), r))
    hit = path_map.get(r.lower())
    if hit is None and "/" in r:
        # Absolute paths written by another OS: try dropping leading segments (mount names).
        parts = r.split("/")
        for i in range(1, len(parts) - 1):
            hit = path_map.get("/".join(parts[i:]).lower())
            if hit:
                break
    return hit


def scan_playlists(device_id: str, mp: Path, rels: list[str]):
    path_map = {r["path"].lower(): r["id"] for r in db.q("SELECT id, path FROM tracks WHERE device_id = ?", (device_id,))}
    known = {p["path"]: p for p in db.q("SELECT * FROM playlists WHERE device_id = ?", (device_id,))}
    for rel in rels:
        try:
            st = (mp / rel).stat()
        except OSError:
            continue
        p = known.get(rel)
        if p and p.get("restored"):
            db.x("UPDATE playlists SET restored = 0 WHERE id = ?", (p["id"],), quiet=True)
        if p and abs(p["mtime"] - st.st_mtime) < 2.5:
            # Unchanged file: just re-resolve entries that were missing.
            for it in db.q("SELECT pos, raw FROM playlist_items WHERE playlist_id = ? AND track_id IS NULL", (p["id"],)):
                tid = resolve(rel, it["raw"], path_map)
                if tid:
                    db.x("UPDATE playlist_items SET track_id = ? WHERE playlist_id = ? AND pos = ?", (tid, p["id"], it["pos"]))
            continue
        entries = parse_playlist((mp / rel).read_bytes())
        pid = p["id"] if p else db.new_id()
        if not p:
            db.x("INSERT INTO playlists (id, device_id, name, path, mtime, updated_at) VALUES (?,?,?,?,?,?)",
                 (pid, device_id, Path(rel).stem, rel, st.st_mtime, db.now()))
        else:
            db.x("UPDATE playlists SET mtime = ?, updated_at = ? WHERE id = ?", (st.st_mtime, db.now(), pid))
        db.x("DELETE FROM playlist_items WHERE playlist_id = ?", (pid,))
        db.many("INSERT INTO playlist_items (playlist_id, pos, track_id, raw) VALUES (?,?,?,?)",
                [(pid, i, resolve(rel, e, path_map), e) for i, e in enumerate(entries)])
    for path, p in known.items():
        if path in rels:
            continue
        if p.get("restored"):
            # Came back from a backup and the DAP no longer has the file: write it again.
            # Entries now resolve against the tracks that are really on the DAP.
            for it in db.q("SELECT pos, raw FROM playlist_items WHERE playlist_id = ?", (p["id"],)):
                tid = resolve(path, it["raw"], path_map) if it["raw"] else None
                db.x("UPDATE playlist_items SET track_id = ? WHERE playlist_id = ? AND pos = ?", (tid, p["id"], it["pos"]), quiet=True)
            db.x("UPDATE playlists SET restored = 0 WHERE id = ?", (p["id"],))
            try:
                write_playlist(p["id"], mp)
            except OSError as e:
                log.warning("restore playlist %s failed: %s", path, e)
            continue
        db.x("DELETE FROM playlists WHERE id = ?", (p["id"],))


def write_playlist(playlist_id: str, mp: Path):
    """Write the playlist file from the index. Paths are relative to the file."""
    pl = db.one("SELECT * FROM playlists WHERE id = ?", (playlist_id,))
    dev = db.one("SELECT * FROM devices WHERE id = ?", (pl["device_id"],))
    items = db.q("""SELECT i.raw, t.path, t.title, t.artist, t.duration, a.albumartist
                    FROM playlist_items i LEFT JOIN tracks t ON t.id = i.track_id
                    LEFT JOIN albums a ON a.id = t.album_id
                    WHERE i.playlist_id = ? ORDER BY i.pos""", (playlist_id,))
    base = posixpath.dirname(pl["path"])
    out = ["#EXTM3U"]
    for it in items:
        if it["path"]:
            if dev["playlist_paths"] == "absolute":
                rel = "/" + it["path"]
            else:
                rel = posixpath.relpath(it["path"], base or ".")
            if dev["playlist_sep"] == "\\":
                rel = rel.replace("/", "\\")
            out.append(f"#EXTINF:{int(it['duration'] or 0)},{it['artist'] or it['albumartist'] or ''} - {it['title']}")
            out.append(rel)
        else:
            out.append(it["raw"])  # keep entries we could not resolve
    target = mp / pl["path"]
    target.parent.mkdir(parents=True, exist_ok=True)
    tmp = target.with_name(target.name + ".part")
    enc = dev["playlist_enc"] if dev["playlist_enc"] in ("utf-8", "utf-8-sig", "cp932") else "utf-8"
    tmp.write_bytes(("\r\n".join(out) + "\r\n").encode(enc, errors="replace"))
    os.replace(tmp, target)
    db.x("UPDATE playlists SET mtime = ?, updated_at = ? WHERE id = ?", (target.stat().st_mtime, db.now(), playlist_id))
