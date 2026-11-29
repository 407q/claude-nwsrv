"""Copy albums from the library onto a mounted DAP, and take them off again."""
import os
import shutil
from pathlib import Path

from . import db, devices, jobs, library

CHUNK = 1 << 20


def _prune_dirs(root: Path, start: Path):
    """Remove now-empty directories from start up to (not including) root."""
    p = start
    while p != root and root in p.parents:
        try:
            p.rmdir()
        except OSError:
            return
        p = p.parent


def _copy(src: Path, dst: Path, on_bytes):
    dst.parent.mkdir(parents=True, exist_ok=True)
    tmp = dst.with_name(dst.name + ".part")
    with open(src, "rb") as fi, open(tmp, "wb") as fo:
        while True:
            b = fi.read(CHUNK)
            if not b:
                break
            fo.write(b)
            on_bytes(len(b))
        fo.flush()
        os.fsync(fo.fileno())
    os.replace(tmp, dst)


def _do_transfer(job, album_id: str, device_id: str):
    mp = devices.mountpoint(device_id)
    if not mp:
        raise RuntimeError("device is not mounted")
    device = db.one("SELECT * FROM devices WHERE id = ?", (device_id,))
    album = db.one("SELECT * FROM albums WHERE id = ?", (album_id,))
    if not device or not album:
        raise RuntimeError("gone")
    started = db.now()
    tracks = db.q("SELECT * FROM tracks WHERE album_id = ? ORDER BY disc, track", (album_id,))
    paths = library.render_paths(device, album, tracks)
    cover = library.album_dir(album_id) / "cover.jpg"
    plan = [(library.track_path(t), paths[t["id"]]) for t in tracks]
    if album["has_art"] and cover.exists() and plan:
        for folder in sorted({str(Path(rel).parent) for _, rel in plan}):
            plan.append((cover, f"{folder}/cover.jpg" if folder != "." else "cover.jpg"))
    total = sum(src.stat().st_size for src, _ in plan) or 1
    free = shutil.disk_usage(mp).free
    if total > free:
        raise RuntimeError(f"not enough space ({total} > {free})")
    done = 0

    def tick(n):
        nonlocal done
        done += n
        job.progress(done / total)

    for i, (src, rel) in enumerate(plan):
        job.progress(done / total, f"{i + 1}/{len(plan)}")
        _copy(src, mp / rel, tick)
    new = {rel for _, rel in plan}
    old = {r["rel_path"] for r in db.q(
        "SELECT rel_path FROM placed_files WHERE device_id = ? AND album_id = ?", (device_id, album_id))}
    for rel in old - new:
        p = mp / rel
        p.unlink(missing_ok=True)
        _prune_dirs(mp, p.parent)
    db.x("DELETE FROM placed_files WHERE device_id = ? AND album_id = ?", (device_id, album_id))
    db.many("INSERT OR REPLACE INTO placed_files (device_id, album_id, rel_path) VALUES (?,?,?)",
            [(device_id, album_id, rel) for rel in new])
    db.x("""INSERT INTO placements (device_id, album_id, synced_at) VALUES (?,?,?)
            ON CONFLICT(device_id, album_id) DO UPDATE SET synced_at = excluded.synced_at""",
         (device_id, album_id, started))
    os.sync()


def _do_remove(job, album_id: str, device_id: str):
    mp = devices.mountpoint(device_id)
    if not mp:
        raise RuntimeError("device is not mounted")
    rows = db.q("SELECT rel_path FROM placed_files WHERE device_id = ? AND album_id = ?",
                (device_id, album_id))
    for i, r in enumerate(rows):
        p = mp / r["rel_path"]
        p.unlink(missing_ok=True)
        _prune_dirs(mp, p.parent)
        job.progress((i + 1) / max(1, len(rows)))
    db.x("DELETE FROM placed_files WHERE device_id = ? AND album_id = ?", (device_id, album_id))
    db.x("DELETE FROM placements WHERE device_id = ? AND album_id = ?", (device_id, album_id))
    os.sync()


def _title(album_id):
    a = db.one("SELECT title FROM albums WHERE id = ?", (album_id,))
    return a["title"] if a else ""


def transfer(album_id: str, device_id: str):
    return jobs.submit(device_id, "transfer", lambda j: _do_transfer(j, album_id, device_id),
                       album_id=album_id, device_id=device_id, title=_title(album_id))


def remove(album_id: str, device_id: str):
    return jobs.submit(device_id, "remove", lambda j: _do_remove(j, album_id, device_id),
                       album_id=album_id, device_id=device_id, title=_title(album_id))
