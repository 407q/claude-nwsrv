"""The tray: uploads and CD rips held on the server until they are written to
a DAP. Metadata is edited here before anything touches the device; writing
("commit") tags the files, copies them with the device's path template, and
indexes them on the device."""
import re
import shutil
from pathlib import Path

import tempfile

from . import art, db, index, jobs, loudness, ops, settings, paths, tags, transcode
from .config import DATA_DIR
from .config import STAGING_DIR

COVER_NAMES = index.COVER_NAMES


def album_dir(aid: str) -> Path:
    return STAGING_DIR / aid


def file_of(t: dict) -> Path:
    return album_dir(t["album_id"]) / f"{t['id']}.{t['ext']}"


def listing():
    return db.q("""SELECT s.*, COUNT(t.id) AS track_count, COALESCE(SUM(t.duration), 0) AS duration,
                   COALESCE(SUM(t.size), 0) AS size
                   FROM stage_albums s LEFT JOIN stage_tracks t ON t.album_id = s.id
                   GROUP BY s.id ORDER BY s.created_at""")


def get(aid: str):
    a = db.one("SELECT * FROM stage_albums WHERE id = ?", (aid,))
    if a:
        a["tracks"] = db.q("SELECT * FROM stage_tracks WHERE album_id = ? ORDER BY disc, track, rowid", (aid,))
    return a


def create_album(title, albumartist, year="", genre="", source="upload", art_key="") -> str:
    aid = db.new_id()
    db.x("""INSERT INTO stage_albums (id, title, albumartist, year, genre, art, source, created_at)
            VALUES (?,?,?,?,?,?,?,?)""", (aid, title, albumartist, year, genre, art_key, source, db.now()))
    album_dir(aid).mkdir(parents=True, exist_ok=True)
    return aid


def add_file(aid: str, src: Path, meta: dict, name="") -> str:
    ext = src.suffix.lower().lstrip(".")
    tid = db.new_id()
    dst = album_dir(aid) / f"{tid}.{ext}"
    shutil.move(str(src), str(dst))
    db.x("""INSERT INTO stage_tracks (id, album_id, ext, disc, track, title, artist, composer, duration,
            codec, sample_rate, bits, channels, bitrate, size, art, name, gain, album_gain)
            VALUES (?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?)""",
         (tid, aid, ext, meta.get("disc") or 1, meta.get("track") or 0, meta.get("title", ""),
          meta.get("artist", ""), meta.get("composer", ""), meta.get("duration", 0), meta.get("codec", ""),
          meta.get("sample_rate", 0), meta.get("bits", 0), meta.get("channels", 0), meta.get("bitrate", 0),
          dst.stat().st_size, meta.get("art", ""), name, meta.get("gain"), meta.get("album_gain")))
    return tid


def ingest(files: list[tuple[str, Path]]) -> list[str]:
    """files: (client-side relative path, temp file). Returns tray album ids."""
    audio = [(n, p) for n, p in files if tags.is_audio(n)]
    images = [(n, p) for n, p in files if Path(n).suffix.lower().lstrip(".") in tags.IMAGE_EXT]
    groups: dict[str, list] = {}
    for name, tmp in audio:
        m = tags.read(tmp)
        if not m["title"]:
            mm = re.match(r"^\s*(\d{1,3})[\s.\-_]+(.+)$", Path(name).stem)
            m["title"] = mm.group(2) if mm else Path(name).stem
            m["track"] = m["track"] or (int(mm.group(1)) if mm else 0)
        folder = str(Path(name).parent) if "/" in name else ""
        album = m["album"] or (Path(folder).name if folder else "") or m["title"]
        m["art"] = art.put_safe(tags.embedded_art(tmp))
        # Without an album artist tag, tracks of the same album in the same folder
        # belong together even if every track has a different artist.
        key = index.album_key(m["albumartist"], album, folder)
        groups.setdefault(key, []).append((name, tmp, m, album, m["albumartist"], folder))
    out = []
    for key, items in groups.items():
        _, _, m0, album, artist, folder = items[0]
        if not artist:
            names = {i[2]["artist"] for i in items if i[2]["artist"]}
            artist = names.pop() if len(names) == 1 else ""   # one artist: that is the album artist
        existing = {index.album_key(a["albumartist"], a["title"]): a["id"]
                    for a in db.q("SELECT * FROM stage_albums") if a["albumartist"]}
        aid = (existing.get(index.album_key(artist, album)) if artist else None) or create_album(album, artist, m0["year"], m0["genre"])
        for name, tmp, m, *_ in sorted(items, key=lambda i: (i[2]["disc"], i[2]["track"], i[0])):
            meta = dict(m)
            if artist and meta["artist"] == artist:
                meta["artist"] = ""
            add_file(aid, tmp, meta, Path(name).name)
        trs = db.q("SELECT id, track, art FROM stage_tracks WHERE album_id = ? ORDER BY disc, track, rowid", (aid,))
        if any(t["track"] == 0 for t in trs):
            n = max(t["track"] for t in trs)
            for t in trs:
                if t["track"] == 0:
                    n += 1
                    db.x("UPDATE stage_tracks SET track = ? WHERE id = ?", (n, t["id"]))
        a = db.one("SELECT art FROM stage_albums WHERE id = ?", (aid,))
        if not a["art"]:
            imgs = [(n, p) for n, p in images if not folder or n.startswith(folder + "/")]
            imgs.sort(key=lambda it: (not any(c in Path(it[0]).stem.lower() for c in COVER_NAMES), it[0]))
            key_art = art.put_safe(imgs[0][1].read_bytes()) if imgs else ""
            key_art = key_art or next((t["art"] for t in trs if t["art"]), "")
            if key_art:
                db.x("UPDATE stage_albums SET art = ? WHERE id = ?", (key_art, aid))
        out.append(aid)
    loudness.submit_stage(out)
    return out


ALBUM_FIELDS = {"title", "albumartist", "year", "genre", "format"}


def patch_album(aid, body):
    body = {k: str(v).strip() for k, v in body.items()}
    if "format" in body:
        body["format"] = transcode.normalize(body["format"], allow_auto=True)
    db.update("stage_albums", aid, body, ALBUM_FIELDS)


def patch_track(tid, body):
    clean = {}
    for k, v in body.items():
        if k in ("disc", "track"):
            try:
                clean[k] = max(1 if k == "disc" else 0, int(v))
            except (TypeError, ValueError):
                pass
        elif k in ("title", "artist", "composer"):
            clean[k] = str(v).strip()
        elif k == "format":
            clean[k] = "" if v in ("", None) else transcode.normalize(str(v))
    db.update("stage_tracks", tid, clean, set(clean))


def set_art(aid, data):
    a = db.one("SELECT art FROM stage_albums WHERE id = ?", (aid,))
    key = art.put(data) if data else ""
    db.x("UPDATE stage_tracks SET art = '' WHERE album_id = ? AND art = ?", (aid, a["art"]))
    db.x("UPDATE stage_albums SET art = ? WHERE id = ?", (key, aid))


def set_track_art(tid, data):
    db.x("UPDATE stage_tracks SET art = ? WHERE id = ?", (art.put(data) if data else "", tid))


def delete_track(tid):
    t = db.one("SELECT * FROM stage_tracks WHERE id = ?", (tid,))
    if t:
        file_of(t).unlink(missing_ok=True)
        db.x("DELETE FROM stage_tracks WHERE id = ?", (tid,))


def delete_album(aid):
    db.x("DELETE FROM stage_albums WHERE id = ?", (aid,))
    shutil.rmtree(album_dir(aid), ignore_errors=True)


def effective_format(a: dict, t: dict, dev: dict):
    """-> (spec, explicit). Track choice > album choice > device default."""
    if t.get("format"):
        return t["format"], True
    if a.get("format") and a["format"] != "auto":
        return a["format"], True
    if dev["convert_uploads"]:
        return dev["default_format"], False
    return "keep", False


def plan(a: dict, dev: dict) -> list[str]:
    """What the album's tracks will be written as on this DAP, "keep" for the ones that go as they are."""
    can = transcode.playable(dev["playable"])
    out = {}
    for t in a["tracks"]:
        spec, explicit = effective_format(a, t, dev)
        out[transcode.resolve(spec, t["codec"], explicit, t["sample_rate"], t["bits"], can, dev["default_format"])] = 1
    return list(out)


def _commit(job, aid: str, device_id: str):
    if settings.get("measure"):
        loudness.measure_stage(aid)     # usually done by now; otherwise this waits for it, or does it
    a = get(aid)
    if not a:
        raise RuntimeError("gone")
    mp = ops.mountpoint(device_id)
    dev = db.one("SELECT * FROM devices WHERE id = ?", (device_id,))
    have = {(t["disc"], t["track"], t["title"].casefold()) for t in db.q(
        """SELECT t.disc, t.track, t.title FROM tracks t JOIN albums al ON al.id = t.album_id
           WHERE al.device_id = ? AND lower(al.title) = lower(?) AND lower(al.albumartist) = lower(?)""",
        (device_id, a["title"], a["albumartist"]))}
    trs = [t for t in a["tracks"] if (t["disc"], t["track"], t["title"].casefold()) not in have]
    if not trs:
        delete_album(aid)
        return {"skipped": len(a["tracks"])}
    total = sum(t["size"] for t in trs) or 1
    if total > shutil.disk_usage(mp).free:
        raise RuntimeError("not enough space on the device")
    dt = max(t["disc"] for t in a["tracks"])
    album_art = art.read(a["art"])
    pa = {**a, "albumartist": index.path_artist(a["albumartist"], [t["artist"] for t in a["tracks"]])}
    can = transcode.playable(dev["playable"])
    done, album_id = 0, None
    work = Path(tempfile.mkdtemp(prefix="write-", dir=DATA_DIR))
    try:
        for i, t in enumerate(trs):
            job.progress(done / total, f"{i + 1}/{len(trs)}")
            src = file_of(t)
            spec, explicit = effective_format(a, t, dev)
            target = transcode.resolve(spec, t["codec"], explicit, t["sample_rate"], t["bits"], can, dev["default_format"])
            if target != "keep":
                src = transcode.convert(src, target, work, t["bits"] or 16, t["sample_rate"], can)
            ext = src.suffix.lstrip(".").lower()
            tt = sum(1 for o in a["tracks"] if o["disc"] == t["disc"])
            tags.write(src, ops.flat_tags(a, t), art.read(t["art"]) if t["art"] else album_art, tt, dt)
            rel = paths.unique(paths.render(dev, pa, t, ext, dt), lambda r: (mp / r).exists())
            ops.copy_file(src, mp / rel)
            done += t["size"]
            job.progress(done / total)
            tid = index.index_file(device_id, mp, rel)
            album_id = db.one("SELECT album_id FROM tracks WHERE id = ?", (tid,))["album_id"]
            file_of(t).unlink(missing_ok=True)
            if src.parent == work:
                src.unlink(missing_ok=True)
            db.x("DELETE FROM stage_tracks WHERE id = ?", (t["id"],))
    finally:
        shutil.rmtree(work, ignore_errors=True)
    index.finalize_albums(device_id, mp, {album_id})
    if a["art"]:
        db.x("UPDATE albums SET art = ? WHERE id = ?", (a["art"], album_id))
    alb = db.one("SELECT * FROM albums WHERE id = ?", (album_id,))
    ops.write_covers(mp, alb)
    delete_album(aid)
    return {"album_id": album_id, "device_id": device_id}


def commit(aid: str, device_id: str):
    a = db.one("SELECT title FROM stage_albums WHERE id = ?", (aid,))
    return jobs.submit(device_id, "write", lambda j: _commit(j, aid, device_id),
                       device_id=device_id, stage_id=aid, title=a["title"] if a else "")
