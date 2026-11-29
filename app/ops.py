"""Changes to a DAP's library: they go to the files on the device first, then
to the index. Everything here needs the device to be mounted and runs under
the device's lane lock, so it never interleaves with a transfer or scan."""
import os
import posixpath
import shutil
from pathlib import Path

from . import art, db, devices, index, jobs, paths, tags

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


def rewrite(album_id: str, only=None):
    """Write tags + artwork into the album's files; move them to the
    template path when the device organizes files; follow up playlists."""
    a = album(album_id)
    dev = db.one("SELECT * FROM devices WHERE id = ?", (a["device_id"],))
    mp = mountpoint(dev["id"])
    trs = a["tracks"]
    dt = max((t["disc"] for t in trs), default=1)
    album_art = art.read(a["art"])
    old_dirs, moved = set(), []
    for t in trs:
        if only is not None and t["id"] not in only:
            continue
        own = bool(t["art"]) and t["art"] != a["art"]
        data = art.read(t["art"]) if own else album_art
        src = mp / t["path"]
        tt = sum(1 for o in trs if o["disc"] == t["disc"])
        tags.write(src, flat_tags(a, t), data, tt, dt)
        rel = t["path"]
        if dev["organize"]:
            ext = posixpath.splitext(t["path"])[1].lstrip(".").lower()
            want = paths.render(dev, a, t, ext, dt)
            if want.lower() != t["path"].lower() or want != t["path"]:
                want = paths.unique(want, lambda r: r.lower() != t["path"].lower() and (mp / r).exists())
                (mp / want).parent.mkdir(parents=True, exist_ok=True)
                os.replace(src, mp / want)
                old_dirs.add(src.parent)
                rel = want
                moved.append(t["id"])
        st = (mp / rel).stat()
        db.x("UPDATE tracks SET path = ?, size = ?, mtime = ?, art = ? WHERE id = ?",
             (rel, st.st_size, st.st_mtime, t["art"] if own else a["art"], t["id"]))
    write_covers(mp, a)
    for d in old_dirs:
        prune(mp, d)
    rewrite_playlists_for(moved, mp)
    db.x("UPDATE albums SET updated_at = ? WHERE id = ?", (db.now(), album_id))


# ---------------------------------------------------------------- album / track edits

ALBUM_FIELDS = ("title", "albumartist", "year", "genre")
TRACK_FIELDS = ("title", "artist", "composer", "disc", "track")


def patch_album(album_id: str, fields: dict) -> str:
    a = album(album_id)
    with locked(a["device_id"]):
        mountpoint(a["device_id"])
        new = {k: str(fields[k]).strip() for k in ALBUM_FIELDS if k in fields}
        merged = {**a, **new}
        key = index.album_key(merged["albumartist"], merged["title"])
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
            target = index.ensure_album(t["device_id"], title, aa, a["year"], a["genre"])
            if target != a["id"]:
                clean["album_id"] = target
        aa_now = db.one("SELECT albumartist FROM albums WHERE id = ?", (target,))["albumartist"]
        if clean.get("artist") == aa_now:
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
        base = "/".join(paths.safe_segment(p) for p in (dev["playlist_dir"] or "").split("/") if p.strip())
        rel = f"{base}/{paths.safe_segment(name)}.m3u8" if base else f"{paths.safe_segment(name)}.m3u8"
        rel = paths.unique(rel, lambda r: (mp / r).exists())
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
    dev = db.one("SELECT * FROM devices WHERE id = ?", (p["device_id"],))
    with locked(p["device_id"]):
        mp = mountpoint(p["device_id"])
        if order is not None:
            old = {r["pos"]: r for r in db.q("SELECT pos, track_id, raw FROM playlist_items WHERE playlist_id = ?", (pid,))}
            _set_items(pid, [old[i] for i in order if i in old])
        if name is not None and name.strip() and name.strip() != p["name"]:
            name = name.strip()
            d = posixpath.dirname(p["path"])
            rel = f"{d}/{paths.safe_segment(name)}.m3u8" if d else f"{paths.safe_segment(name)}.m3u8"
            rel = paths.unique(rel, lambda r: r.lower() != p["path"].lower() and (mp / r).exists())
            if (mp / p["path"]).exists():
                os.replace(mp / p["path"], mp / rel)
            db.x("UPDATE playlists SET name = ?, path = ? WHERE id = ?", (name, rel, pid))
        del dev
        index.write_playlist(pid, mp)


def delete_playlist(pid: str):
    p = db.one("SELECT * FROM playlists WHERE id = ?", (pid,))
    with locked(p["device_id"]):
        mp = mountpoint(p["device_id"])
        (mp / p["path"]).unlink(missing_ok=True)
        db.x("DELETE FROM playlists WHERE id = ?", (pid,))


# ---------------------------------------------------------------- transfer between DAPs

def _match_key(album_key: str, t: dict):
    return (album_key, t["disc"], t["track"], t["title"].strip().casefold())


def transfer(job, src: str, dst: str, album_ids=(), track_ids=(), playlist_ids=()):
    """Copy albums / tracks / playlists from one DAP to another. Tracks the
    target already has (same album, disc, number and title) are not copied
    again; playlists are recreated on the target pointing at its own files."""
    mps, mpd = mountpoint(src), mountpoint(dst)
    dev_d = db.one("SELECT * FROM devices WHERE id = ?", (dst,))
    wanted = list(_tracks_of(track_ids, album_ids))
    for pid in playlist_ids:
        wanted += [r["track_id"] for r in db.q(
            "SELECT track_id FROM playlist_items WHERE playlist_id = ? AND track_id IS NOT NULL ORDER BY pos", (pid,))]
    seen, order = set(), []
    for t in wanted:
        if t not in seen:
            seen.add(t)
            order.append(t)
    rows = [db.one("""SELECT t.*, a.key AS akey, a.title AS atitle, a.albumartist, a.year, a.genre, a.art AS aart
                      FROM tracks t JOIN albums a ON a.id = t.album_id WHERE t.id = ?""", (tid,)) for tid in order]
    rows = [r for r in rows if r]
    have = {_match_key(r["key"], r): r["id"] for r in db.q(
        "SELECT t.id, t.disc, t.track, t.title, a.key FROM tracks t JOIN albums a ON a.id = t.album_id WHERE t.device_id = ?", (dst,))}
    todo = [r for r in rows if _match_key(r["akey"], r) not in have]
    total = sum(r["size"] for r in todo) or 1
    free = shutil.disk_usage(mpd).free
    if total > free:
        raise RuntimeError(f"not enough space on target ({total // 1_000_000} MB > {free // 1_000_000} MB)")
    disctotals = {}
    for r in rows:
        disctotals[r["album_id"]] = max(disctotals.get(r["album_id"], 1), r["disc"])
    mapping = {r["id"]: have[_match_key(r["akey"], r)] for r in rows if _match_key(r["akey"], r) in have}
    done = 0

    def tick(n):
        nonlocal done
        done += n
        job.progress(done / total)

    touched = set()
    for i, r in enumerate(todo):
        job.progress(done / total, f"{i + 1}/{len(todo)}")
        a = {"title": r["atitle"], "albumartist": r["albumartist"], "year": r["year"], "genre": r["genre"]}
        ext = posixpath.splitext(r["path"])[1].lstrip(".").lower()
        rel = paths.unique(paths.render(dev_d, a, r, ext, disctotals[r["album_id"]]), lambda x: (mpd / x).exists())
        copy_file(mps / r["path"], mpd / rel, tick)
        tid = index.index_file(dst, mpd, rel)
        mapping[r["id"]] = tid
        touched.add(db.one("SELECT album_id FROM tracks WHERE id = ?", (tid,))["album_id"])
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
            base = "/".join(paths.safe_segment(x) for x in (dev_d["playlist_dir"] or "").split("/") if x.strip())
            rel = f"{base}/{paths.safe_segment(p['name'])}.m3u8" if base else f"{paths.safe_segment(p['name'])}.m3u8"
            rel = paths.unique(rel, lambda x: (mpd / x).exists())
            npid = db.new_id()
            db.x("INSERT INTO playlists (id, device_id, name, path, updated_at) VALUES (?,?,?,?,?)",
                 (npid, dst, p["name"], rel, db.now()))
            _set_items(npid, items)
            index.write_playlist(npid, mpd)
    os.sync()
    return {"copied": len(todo), "skipped": len(rows) - len(todo)}


def submit_transfer(src: str, dst: str, album_ids=(), track_ids=(), playlist_ids=()):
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
    return jobs.submit(dst, "transfer", lambda j: transfer(j, src, dst, album_ids, track_ids, playlist_ids),
                       device_id=dst, source_id=src, title=title)
