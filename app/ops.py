"""Changes to a DAP's library: they go to the files on the device first, then
to the index. Everything here needs the device to be mounted and runs under
the device's lane lock, so it never interleaves with a transfer or scan."""
import os
import posixpath
import shutil
from pathlib import Path

import tempfile

from . import art, db, devices, index, jobs, paths, tags, transcode
from .config import DATA_DIR

CHUNK = 1 << 20
OUR_COVERS = {"cover.jpg", "folder.jpg", "front.jpg"}


class NotMounted(Exception):
    pass


def mountpoint(device_id: str) -> Path:
    mp = devices.mountpoint(device_id)
    if not mp:
        raise NotMounted(device_id)
    return mp


def locked(device_id: str):
    return jobs.lane_lock(device_id)


# ---------------------------------------------------------------- reading

def album(album_id: str) -> dict | None:
    a = db.one("SELECT * FROM albums WHERE id = ?", (album_id,))
    if a:
        a["tracks"] = db.q("SELECT * FROM tracks WHERE album_id = ? ORDER BY disc, track, path", (album_id,))
    return a


def track(track_id: str) -> dict | None:
    t = db.one("""SELECT t.*, a.title AS album, a.albumartist, a.year, a.genre, a.art AS album_art
                  FROM tracks t JOIN albums a ON a.id = t.album_id WHERE t.id = ?""", (track_id,))
    if t:
        t["playlists"] = db.q("""SELECT DISTINCT p.id, p.name FROM playlist_items i JOIN playlists p ON p.id = i.playlist_id
                                 WHERE i.track_id = ? ORDER BY p.name""", (track_id,))
    return t


# ---------------------------------------------------------------- file helpers

def copy_file(src: Path, dst: Path, on_bytes=None):
    dst.parent.mkdir(parents=True, exist_ok=True)
    tmp = dst.with_name(dst.name + ".part")
    with open(src, "rb") as fi, open(tmp, "wb") as fo:
        while True:
            b = fi.read(CHUNK)
            if not b:
                break
            fo.write(b)
            if on_bytes:
                on_bytes(len(b))
        fo.flush()
        os.fsync(fo.fileno())
    os.replace(tmp, dst)


def prune(mp: Path, d: Path):
    """Remove directories that hold nothing but the cover we wrote."""
    p = d
    while p != mp and mp in p.parents:
        try:
            entries = list(os.scandir(p))
        except OSError:
            return
        if any(e.is_dir() or e.name.lower() not in OUR_COVERS for e in entries):
            return
        for e in entries:
            os.unlink(e.path)
        p.rmdir()
        p = p.parent


def write_covers(mp: Path, album_row: dict):
    data = art.read(album_row["art"])
    dirs = {posixpath.dirname(t["path"]) for t in db.q("SELECT path FROM tracks WHERE album_id = ?", (album_row["id"],))}
    for d in dirs:
        target = mp / d / "cover.jpg" if d else mp / "cover.jpg"
        if data:
            target.write_bytes(data)
        elif target.exists():
            target.unlink()


def flat_tags(a: dict, t: dict) -> dict:
    return {"title": t["title"], "artist": t["artist"] or a["albumartist"], "album": a["title"],
            "albumartist": a["albumartist"], "year": a["year"], "genre": a["genre"],
            "composer": t.get("composer", ""), "track": t["track"], "disc": t["disc"]}


def rewrite_playlists_for(track_ids, mp: Path):
    if not track_ids:
        return
    marks = ",".join("?" * len(track_ids))
    for r in db.q(f"SELECT DISTINCT playlist_id FROM playlist_items WHERE track_id IN ({marks})", tuple(track_ids)):
        index.write_playlist(r["playlist_id"], mp)


def album_for_paths(album_row: dict) -> dict:
    """The album as the path template sees it: compilations without an
    album artist tag are filed under Various Artists."""
    artists = [r["artist"] for r in db.q("SELECT artist FROM tracks WHERE album_id = ?", (album_row["id"],))]
    return {**album_row, "albumartist": index.path_artist(album_row["albumartist"], artists)}


def rewrite(album_id: str, only=None):
    """Write tags + artwork into the album's files. Files stay where they are:
    moving them is a separate, explicit action (reorganize)."""
    a = album(album_id)
    dev = db.one("SELECT * FROM devices WHERE id = ?", (a["device_id"],))
    mp = mountpoint(dev["id"])
    trs = a["tracks"]
    dt = max((t["disc"] for t in trs), default=1)
    album_art = art.read(a["art"])
    for t in trs:
        if only is not None and t["id"] not in only:
            continue
        own = bool(t["art"]) and t["art"] != a["art"]
        data = art.read(t["art"]) if own else album_art
        tt = sum(1 for o in trs if o["disc"] == t["disc"])
        tags.write(mp / t["path"], flat_tags(a, t), data, tt, dt)
        st = (mp / t["path"]).stat()
        db.x("UPDATE tracks SET size = ?, mtime = ?, art = ? WHERE id = ?",
             (st.st_size, st.st_mtime, t["art"] if own else a["art"], t["id"]))
    write_covers(mp, a)
    db.x("UPDATE albums SET updated_at = ? WHERE id = ?", (db.now(), album_id))


def reorganize(job, device_id: str):
    """Move every track on the device to where the current template says."""
    mp = mountpoint(device_id)
    dev = db.one("SELECT * FROM devices WHERE id = ?", (device_id,))
    albums = db.q("SELECT * FROM albums WHERE device_id = ?", (device_id,))
    moved, old_dirs, n = [], set(), 0
    total = max(1, db.one("SELECT COUNT(*) AS n FROM tracks WHERE device_id = ?", (device_id,))["n"])
    for a in albums:
        trs = db.q("SELECT * FROM tracks WHERE album_id = ? ORDER BY disc, track", (a["id"],))
        pa = album_for_paths(a)
        dt = max((t["disc"] for t in trs), default=1)
        for t in trs:
            n += 1
            job.progress(n / total, f"{n}/{total}")
            ext = posixpath.splitext(t["path"])[1].lstrip(".").lower()
            want = paths.render(dev, pa, t, ext, dt)
            if want == t["path"]:
                continue
            want = paths.unique(want, lambda r: r.lower() != t["path"].lower() and (mp / r).exists())
            (mp / want).parent.mkdir(parents=True, exist_ok=True)
            os.replace(mp / t["path"], mp / want)
            old_dirs.add((mp / t["path"]).parent)
            db.x("UPDATE tracks SET path = ? WHERE id = ?", (want, t["id"]))
            moved.append(t["id"])
        if a["art"]:
            write_covers(mp, a)
    for d in sorted(old_dirs, key=lambda p: -len(p.parts)):
        prune(mp, d)
    rewrite_playlists_for(moved, mp)
    os.sync()
    return {"moved": len(moved)}


def count_moves(dev: dict) -> int:
    """Tracks whose path differs from what the template says (index only, no I/O)."""
    n = 0
    for a in db.q("SELECT * FROM albums WHERE device_id = ?", (dev["id"],)):
        trs = db.q("SELECT * FROM tracks WHERE album_id = ?", (a["id"],))
        pa = album_for_paths(a)
        dt = max((t["disc"] for t in trs), default=1)
        for t in trs:
            ext = posixpath.splitext(t["path"])[1].lstrip(".").lower()
            if paths.render(dev, pa, t, ext, dt) != t["path"]:
                n += 1
    return n


def submit_reorganize(device_id: str):
    return jobs.submit(device_id, "reorganize", lambda j: reorganize(j, device_id), device_id=device_id, title="")


def relayout_playlists(device_id: str):
    """Rewrite every playlist after its format settings changed: folder,
    extension, encoding, separator, relative/absolute paths."""
    dev = db.one("SELECT * FROM devices WHERE id = ?", (device_id,))
    with locked(device_id):
        mp = mountpoint(device_id)
        for p in db.q("SELECT * FROM playlists WHERE device_id = ?", (device_id,)):
            want = _playlist_rel(dev, p["name"])
            if want != p["path"]:
                want = paths.unique(want, lambda r: r.lower() != p["path"].lower() and (mp / r).exists())
                db.x("UPDATE playlists SET path = ? WHERE id = ?", (want, p["id"]))
                index.write_playlist(p["id"], mp)
                if (mp / p["path"]).exists() and p["path"].lower() != want.lower():
                    (mp / p["path"]).unlink()
                    prune(mp, (mp / p["path"]).parent)
            else:
                index.write_playlist(p["id"], mp)


def _playlist_rel(dev: dict, name: str) -> str:
    base = "/".join(paths.safe_segment(x) for x in (dev["playlist_dir"] or "").split("/") if x.strip())
    fname = f"{paths.safe_segment(name)}.{dev['playlist_ext'] or 'm3u8'}"
    return f"{base}/{fname}" if base else fname


# ---------------------------------------------------------------- format conversion on the device

def convert(job, track_ids: list[str], spec: str):
    """Re-encode tracks on the device into another format. The track keeps
    its identity (playlists keep pointing at it); its file gets the new extension."""
    if not track_ids:
        return {}
    dev_id = db.one("SELECT device_id FROM tracks WHERE id = ?", (track_ids[0],))["device_id"]
    mp = mountpoint(dev_id)
    dev = db.one("SELECT * FROM devices WHERE id = ?", (dev_id,))
    can = transcode.playable(dev["playable"])
    work = Path(tempfile.mkdtemp(prefix="conv-", dir=DATA_DIR))
    changed = []
    try:
        for i, tid in enumerate(track_ids):
            job.progress(i / len(track_ids), f"{i + 1}/{len(track_ids)}")
            t = db.one("SELECT * FROM tracks WHERE id = ?", (tid,))
            if not t:
                continue
            target = transcode.resolve(spec, t["codec"], True, t["sample_rate"], t["bits"], can, dev["default_format"])
            if target == "keep":
                continue
            a = album(t["album_id"])
            src = mp / t["path"]
            out = transcode.convert(src, target, work, t["bits"] or 16, t["sample_rate"], can)
            dt = max(x["disc"] for x in a["tracks"])
            tt = sum(1 for o in a["tracks"] if o["disc"] == t["disc"])
            own = bool(t["art"]) and t["art"] != a["art"]
            tags.write(out, flat_tags(a, t), art.read(t["art"] if own else a["art"]), tt, dt)
            new_rel = posixpath.splitext(t["path"])[0] + "." + transcode.ext_for(target, "")
            new_rel = paths.unique(new_rel, lambda r: r.lower() != t["path"].lower() and (mp / r).exists())
            copy_file(out, mp / new_rel)
            out.unlink(missing_ok=True)
            if new_rel.lower() != t["path"].lower():
                src.unlink(missing_ok=True)
            db.x("UPDATE tracks SET path = ? WHERE id = ?", (new_rel, tid))
            index.index_file(dev_id, mp, new_rel)
            db.x("UPDATE tracks SET album_id = ? WHERE id = ?", (a["id"], tid))
            changed.append(tid)
    finally:
        shutil.rmtree(work, ignore_errors=True)
    index.finalize_albums(dev_id, mp)
    rewrite_playlists_for(changed, mp)
    os.sync()
    return {"converted": len(changed)}


def submit_convert(track_ids: list[str], spec: str, title: str):
    dev_id = db.one("SELECT device_id FROM tracks WHERE id = ?", (track_ids[0],))["device_id"]
    spec = transcode.normalize(spec)
    return jobs.submit(dev_id, "convert", lambda j: convert(j, track_ids, spec), device_id=dev_id, title=title)


# ---------------------------------------------------------------- album / track edits

ALBUM_FIELDS = ("title", "albumartist", "year", "genre")
TRACK_FIELDS = ("title", "artist", "composer", "disc", "track")


def patch_album(album_id: str, fields: dict) -> str:
    a = album(album_id)
    with locked(a["device_id"]):
        mountpoint(a["device_id"])
        new = {k: str(fields[k]).strip() for k in ALBUM_FIELDS if k in fields}
        merged = {**a, **new}
        folder = posixpath.dirname(a["tracks"][0]["path"]) if a["tracks"] else ""
        key = index.album_key(merged["albumartist"], merged["title"], folder)
        other = db.one("SELECT id FROM albums WHERE device_id = ? AND key = ? AND id != ?",
                       (a["device_id"], key, album_id))
        if other:
            # Renamed onto an album that already exists: the two become one.
            db.x("UPDATE tracks SET album_id = ? WHERE album_id = ?", (other["id"], album_id))
            db.x("DELETE FROM albums WHERE id = ?", (album_id,))
            album_id = other["id"]
        db.x("UPDATE albums SET title = ?, albumartist = ?, year = ?, genre = ?, key = ? WHERE id = ?",
             (merged["title"], merged["albumartist"], merged["year"], merged["genre"], key, album_id))
        rewrite(album_id)
        return album_id


def patch_track(track_id: str, fields: dict) -> str:
    t = db.one("SELECT * FROM tracks WHERE id = ?", (track_id,))
    a = db.one("SELECT * FROM albums WHERE id = ?", (t["album_id"],))
    with locked(t["device_id"]):
        mp = mountpoint(t["device_id"])
        clean = {}
        for k in TRACK_FIELDS:
            if k not in fields:
                continue
            if k in ("disc", "track"):
                try:
                    clean[k] = max(1 if k == "disc" else 0, int(fields[k]))
                except (TypeError, ValueError):
                    pass
            else:
                clean[k] = str(fields[k]).strip()
        target = a["id"]
        if "album" in fields or "albumartist" in fields:
            title = str(fields.get("album", a["title"])).strip()
            aa = str(fields.get("albumartist", a["albumartist"])).strip()
            target = index.ensure_album(t["device_id"], title, aa, a["year"], a["genre"], posixpath.dirname(t["path"]))
            if target != a["id"]:
                clean["album_id"] = target
        aa_now = db.one("SELECT albumartist FROM albums WHERE id = ?", (target,))["albumartist"]
        if aa_now and clean.get("artist") == aa_now:
            clean["artist"] = ""   # same as album artist: inherit
        if clean:
            cols = ", ".join(f"{k} = ?" for k in clean)
            db.x(f"UPDATE tracks SET {cols} WHERE id = ?", (*clean.values(), track_id))
        if target != a["id"]:
            index.finalize_albums(t["device_id"], mp, {a["id"], target})
            # Track counts changed in both albums.
            if db.one("SELECT id FROM albums WHERE id = ?", (a["id"],)):
                rewrite(a["id"])
            rewrite(target)
        else:
            rewrite(target, {track_id} if not {"disc", "track"} & clean.keys() else None)
        return target


def set_album_art(album_id: str, data: bytes | None) -> str:
    a = db.one("SELECT * FROM albums WHERE id = ?", (album_id,))
    with locked(a["device_id"]):
        mountpoint(a["device_id"])
        key = art.put(data) if data else ""
        # Tracks that showed the album cover follow it; tracks with their own art keep it.
        db.x("UPDATE tracks SET art = ? WHERE album_id = ? AND (art = ? OR art = '')", (key, album_id, a["art"]))
        db.x("UPDATE albums SET art = ? WHERE id = ?", (key, album_id))
        rewrite(album_id)
        return album_id


def set_track_art(track_id: str, data: bytes | None) -> str:
    t = db.one("SELECT * FROM tracks WHERE id = ?", (track_id,))
    a = db.one("SELECT * FROM albums WHERE id = ?", (t["album_id"],))
    with locked(t["device_id"]):
        mountpoint(t["device_id"])
        key = art.put(data) if data else a["art"]
        db.x("UPDATE tracks SET art = ? WHERE id = ?", (key, track_id))
        rewrite(a["id"], {track_id})
        return a["id"]


def _drop_from_playlists(track_ids, mp):
    marks = ",".join("?" * len(track_ids))
    pids = [r["playlist_id"] for r in db.q(
        f"SELECT DISTINCT playlist_id FROM playlist_items WHERE track_id IN ({marks})", tuple(track_ids))]
    for pid in pids:
        keep = db.q(f"SELECT track_id, raw FROM playlist_items WHERE playlist_id = ? AND (track_id IS NULL OR track_id NOT IN ({marks})) ORDER BY pos",
                    (pid, *track_ids))
        _set_items(pid, keep)
        index.write_playlist(pid, mp)


def delete_tracks(track_ids: list[str]):
    if not track_ids:
        return
    first = db.one("SELECT device_id FROM tracks WHERE id = ?", (track_ids[0],))
    if not first:
        return
    dev_id = first["device_id"]
    with locked(dev_id):
        mp = mountpoint(dev_id)
        rows = [r for r in (db.one("SELECT * FROM tracks WHERE id = ?", (tid,)) for tid in track_ids) if r]
        _drop_from_playlists([r["id"] for r in rows], mp)
        albums = set()
        for r in rows:
            p = mp / r["path"]
            p.unlink(missing_ok=True)
            prune(mp, p.parent)
            db.x("DELETE FROM tracks WHERE id = ?", (r["id"],))
            albums.add(r["album_id"])
        index.finalize_albums(dev_id, mp, albums)
        for aid in albums:
            if db.one("SELECT id FROM albums WHERE id = ?", (aid,)):
                rewrite(aid)   # track totals changed


def delete_albums(album_ids: list[str]):
    ids = [t["id"] for aid in album_ids for t in db.q("SELECT id FROM tracks WHERE album_id = ?", (aid,))]
    delete_tracks(ids)


# ---------------------------------------------------------------- playlists

def playlist(pid: str) -> dict | None:
    p = db.one("SELECT * FROM playlists WHERE id = ?", (pid,))
    if p:
        p["items"] = db.q("""SELECT i.pos, i.raw, t.id AS track_id, t.title, t.artist, t.duration, t.art,
                             t.codec, a.id AS album_id, a.title AS album, a.albumartist, a.art AS album_art
                             FROM playlist_items i LEFT JOIN tracks t ON t.id = i.track_id
                             LEFT JOIN albums a ON a.id = t.album_id
                             WHERE i.playlist_id = ? ORDER BY i.pos""", (pid,))
    return p


def _set_items(pid: str, items: list[dict]):
    db.x("DELETE FROM playlist_items WHERE playlist_id = ?", (pid,))
    db.many("INSERT INTO playlist_items (playlist_id, pos, track_id, raw) VALUES (?,?,?,?)",
            [(pid, i, it.get("track_id"), it.get("raw") or "") for i, it in enumerate(items)])
    db.x("UPDATE playlists SET updated_at = ? WHERE id = ?", (db.now(), pid))


def _tracks_of(track_ids=(), album_ids=()):
    out = list(track_ids)
    for aid in album_ids:
        out += [t["id"] for t in db.q("SELECT id FROM tracks WHERE album_id = ? ORDER BY disc, track", (aid,))]
    return out


def create_playlist(device_id: str, name: str, track_ids=(), album_ids=()) -> str:
    dev = db.one("SELECT * FROM devices WHERE id = ?", (device_id,))
    with locked(device_id):
        mp = mountpoint(device_id)
        name = name.strip() or "Playlist"
        rel = paths.unique(_playlist_rel(dev, name), lambda r: (mp / r).exists())
        pid = db.new_id()
        db.x("INSERT INTO playlists (id, device_id, name, path, updated_at) VALUES (?,?,?,?,?)",
             (pid, device_id, name, rel, db.now()))
        _set_items(pid, [{"track_id": t} for t in _tracks_of(track_ids, album_ids)])
        index.write_playlist(pid, mp)
        return pid


def add_to_playlist(pid: str, track_ids=(), album_ids=()):
    p = db.one("SELECT * FROM playlists WHERE id = ?", (pid,))
    with locked(p["device_id"]):
        mp = mountpoint(p["device_id"])
        items = db.q("SELECT track_id, raw FROM playlist_items WHERE playlist_id = ? ORDER BY pos", (pid,))
        items += [{"track_id": t} for t in _tracks_of(track_ids, album_ids)]
        _set_items(pid, items)
        index.write_playlist(pid, mp)


def patch_playlist(pid: str, name: str | None = None, order: list[int] | None = None):
    """Rename, and/or reorder/remove by giving the new sequence of old positions."""
    p = db.one("SELECT * FROM playlists WHERE id = ?", (pid,))
    with locked(p["device_id"]):
        mp = mountpoint(p["device_id"])
        if order is not None:
            old = {r["pos"]: r for r in db.q("SELECT pos, track_id, raw FROM playlist_items WHERE playlist_id = ?", (pid,))}
            _set_items(pid, [old[i] for i in order if i in old])
        if name is not None and name.strip() and name.strip() != p["name"]:
            name = name.strip()
            d = posixpath.dirname(p["path"])
            fname = f"{paths.safe_segment(name)}{posixpath.splitext(p['path'])[1] or '.m3u8'}"
            rel = f"{d}/{fname}" if d else fname
            rel = paths.unique(rel, lambda r: r.lower() != p["path"].lower() and (mp / r).exists())
            if (mp / p["path"]).exists():
                os.replace(mp / p["path"], mp / rel)
            db.x("UPDATE playlists SET name = ?, path = ? WHERE id = ?", (name, rel, pid))
        index.write_playlist(pid, mp)


def delete_playlist(pid: str):
    p = db.one("SELECT * FROM playlists WHERE id = ?", (pid,))
    with locked(p["device_id"]):
        mp = mountpoint(p["device_id"])
        (mp / p["path"]).unlink(missing_ok=True)
        db.x("DELETE FROM playlists WHERE id = ?", (pid,))


# ---------------------------------------------------------------- transfer between DAPs

def _match_key(albumartist: str, album_title: str, t: dict):
    """Same album (by names, not by folder), disc, number and title = same track."""
    return (albumartist.strip().casefold(), album_title.strip().casefold(), t["disc"], t["track"], t["title"].strip().casefold())


def _transfer_rows(track_ids=(), album_ids=(), playlist_ids=()) -> list[dict]:
    wanted = list(_tracks_of(track_ids, album_ids))
    for pid in playlist_ids:
        wanted += [r["track_id"] for r in db.q(
            "SELECT track_id FROM playlist_items WHERE playlist_id = ? AND track_id IS NOT NULL ORDER BY pos", (pid,))]
    rows = [db.one("""SELECT t.*, a.title AS atitle, a.albumartist, a.year, a.genre, a.art AS aart
                      FROM tracks t JOIN albums a ON a.id = t.album_id WHERE t.id = ?""", (tid,)) for tid in dict.fromkeys(wanted)]
    return [r for r in rows if r]


def _on_device(device_id: str) -> dict:
    return {_match_key(r["albumartist"], r["atitle"], r): r["id"] for r in db.q(
        """SELECT t.id, t.disc, t.track, t.title, a.title AS atitle, a.albumartist
           FROM tracks t JOIN albums a ON a.id = t.album_id WHERE t.device_id = ?""", (device_id,))}


def transfer_preview(dst: str, album_ids=(), track_ids=(), playlist_ids=()) -> dict:
    """What "as it is" would really mean: the tracks the target cannot play are converted anyway."""
    dev = db.one("SELECT * FROM devices WHERE id = ?", (dst,))
    can, have = transcode.playable(dev["playable"]), _on_device(dst)
    todo = [r for r in _transfer_rows(track_ids, album_ids, playlist_ids)
            if _match_key(r["albumartist"], r["atitle"], r) not in have]
    to = [s for s in (transcode.resolve("keep", r["codec"], False, r["sample_rate"], r["bits"], can, dev["default_format"])
                      for r in todo) if s != "keep"]
    return {"tracks": len(todo), "converted": len(to), "formats": sorted(set(to))}


def transfer(job, src: str, dst: str, album_ids=(), track_ids=(), playlist_ids=(), convert_to_default=False):
    """Copy albums / tracks / playlists from one DAP to another. Tracks the
    target already has (same album, disc, number and title) are not copied
    again; playlists are recreated on the target pointing at its own files."""
    mps, mpd = mountpoint(src), mountpoint(dst)
    dev_d = db.one("SELECT * FROM devices WHERE id = ?", (dst,))
    rows = _transfer_rows(track_ids, album_ids, playlist_ids)
    have = _on_device(dst)
    mk = lambda r: _match_key(r["albumartist"], r["atitle"], r)
    todo = [r for r in rows if mk(r) not in have]
    total = sum(r["size"] for r in todo) or 1
    free = shutil.disk_usage(mpd).free
    if total > free:
        raise RuntimeError(f"not enough space on target ({total // 1_000_000} MB > {free // 1_000_000} MB)")
    disctotals = {}
    for r in rows:
        disctotals[r["album_id"]] = max(disctotals.get(r["album_id"], 1), r["disc"])
    mapping = {r["id"]: have[mk(r)] for r in rows if mk(r) in have}
    path_albums = {}
    done = 0

    def tick(n):
        nonlocal done
        done += n
        job.progress(done / total)

    touched = set()
    can = transcode.playable(dev_d["playable"])
    spec = dev_d["default_format"] if convert_to_default else "keep"
    work = Path(tempfile.mkdtemp(prefix="xfer-", dir=DATA_DIR))
    for i, r in enumerate(todo):
        job.progress(done / total, f"{i + 1}/{len(todo)}")
        if r["album_id"] not in path_albums:
            path_albums[r["album_id"]] = album_for_paths(db.one("SELECT * FROM albums WHERE id = ?", (r["album_id"],)))
        a = path_albums[r["album_id"]]
        source = mps / r["path"]
        # Convert to the target's default if asked; always end up with something it plays.
        target = transcode.resolve(spec, r["codec"], False, r["sample_rate"], r["bits"], can, dev_d["default_format"])
        if target != "keep":
            source = transcode.convert(source, target, work, r["bits"] or 16, r["sample_rate"], can)
            src_album = {"title": r["atitle"], "albumartist": r["albumartist"], "year": r["year"], "genre": r["genre"]}
            tt = db.one("SELECT COUNT(*) AS n FROM tracks WHERE album_id = ? AND disc = ?", (r["album_id"], r["disc"]))["n"]
            tags.write(source, flat_tags(src_album, r), art.read(r["art"] or r["aart"]), tt, disctotals[r["album_id"]])
        ext = source.suffix.lstrip(".").lower()
        rel = paths.unique(paths.render(dev_d, a, r, ext, disctotals[r["album_id"]]), lambda x: (mpd / x).exists())
        copy_file(source, mpd / rel, tick if target == "keep" else None)
        if target != "keep":
            tick(r["size"])
            source.unlink(missing_ok=True)
        tid = index.index_file(dst, mpd, rel)
        mapping[r["id"]] = tid
        touched.add(db.one("SELECT album_id FROM tracks WHERE id = ?", (tid,))["album_id"])
    shutil.rmtree(work, ignore_errors=True)
    index.finalize_albums(dst, mpd, touched)
    for aid in touched:
        a = db.one("SELECT * FROM albums WHERE id = ?", (aid,))
        if a and a["art"]:
            write_covers(mpd, a)
    for pid in playlist_ids:
        p = db.one("SELECT * FROM playlists WHERE id = ?", (pid,))
        items = [{"track_id": mapping.get(r["track_id"])} for r in db.q(
            "SELECT track_id FROM playlist_items WHERE playlist_id = ? AND track_id IS NOT NULL ORDER BY pos", (pid,))]
        items = [it for it in items if it["track_id"]]
        same = db.one("SELECT id FROM playlists WHERE device_id = ? AND name = ?", (dst, p["name"]))
        if same:
            _set_items(same["id"], items)
            index.write_playlist(same["id"], mpd)
        else:
            rel = paths.unique(_playlist_rel(dev_d, p["name"]), lambda x: (mpd / x).exists())
            npid = db.new_id()
            db.x("INSERT INTO playlists (id, device_id, name, path, updated_at) VALUES (?,?,?,?,?)",
                 (npid, dst, p["name"], rel, db.now()))
            _set_items(npid, items)
            index.write_playlist(npid, mpd)
    os.sync()
    return {"copied": len(todo), "skipped": len(rows) - len(todo)}


def submit_transfer(src: str, dst: str, album_ids=(), track_ids=(), playlist_ids=(), convert_to_default=False):
    title = ""
    if album_ids:
        a = db.one("SELECT title FROM albums WHERE id = ?", (album_ids[0],))
        title = a["title"] if a else ""
    elif playlist_ids:
        p = db.one("SELECT name FROM playlists WHERE id = ?", (playlist_ids[0],))
        title = p["name"] if p else ""
    n = len(album_ids) + len(playlist_ids) + len(track_ids)
    if n > 1:
        title = f"{title} +{n - 1}"
    return jobs.submit(dst, "transfer", lambda j: transfer(j, src, dst, album_ids, track_ids, playlist_ids, convert_to_default),
                       device_id=dst, source_id=src, title=title)
