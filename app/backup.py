"""Backups: everything DapDock knows, and the music on the DAPs.

A backup is one zip. The settings, every registered DAP with its settings and
each DAP's index (albums, tracks with their tags and paths, playlists) are
small JSON files. The music of every DAP that is mounted when the backup is
made goes in with its folder structure as it is on the DAP:

    manifest.json           format, time, counts, what each DAP contributed
    settings.json
    devices.json
    library/<device>.json   albums, tracks, playlists, playlist_items
    files/<DAP name>/...    the DAP's music, playlists, covers and lyrics, as they are
    art/<key>.jpg           only when artwork is included

Audio is stored without recompression (it is compressed already), so making a
backup is about as fast as copying the files, and the zip opens anywhere.

Restoring brings back the registrations, settings and indexes, and copies the
music each mounted DAP no longer has back onto it (adding only, never
deleting). A DAP's music can also be written back onto another DAP, such as a
replacement. A safety backup (without music) is taken before every restore.
"""
import hashlib
import json
import logging
import os
import re
import shutil
import threading
import time
import zipfile
from datetime import datetime
from pathlib import Path

from . import art, db, devices, index, jobs, paths, settings, tags
from .config import BACKUP_DIR

log = logging.getLogger("dapdock.backup")

FORMAT = 1
NAME = re.compile(r"^dapdock-\d{8}-\d{6}(-[a-z]+)?\.zip$")
# Change on their own all the time; kept in the backup, left out of the fingerprint.
VOLATILE = {"last_seen", "usage_total", "usage_used", "scanned_at"}
INTERVALS = {"daily": 86400, "weekly": 7 * 86400}
LIBRARY_TABLES = ("albums", "tracks", "playlists", "playlist_items")
EXTRA_EXT = {"lrc", "txt", "cue"}     # lyrics and cue sheets next to the music


class BackupError(Exception):
    pass


def _dump(obj) -> bytes:
    return json.dumps(obj, ensure_ascii=False, separators=(",", ":")).encode()


def snapshot() -> dict:
    """The JSON documents of a backup, and a fingerprint of their content."""
    devs = db.q("SELECT * FROM devices ORDER BY created_at")
    docs = {
        "settings.json": {r["key"]: json.loads(r["value"]) for r in db.q("SELECT key, value FROM settings")},
        "devices.json": devs,
    }
    for d in devs:
        docs[f"library/{d['id']}.json"] = {
            "albums": db.q("SELECT * FROM albums WHERE device_id = ?", (d["id"],)),
            "tracks": db.q("SELECT * FROM tracks WHERE device_id = ?", (d["id"],)),
            "playlists": db.q("SELECT * FROM playlists WHERE device_id = ?", (d["id"],)),
            # The track's path rides along, so an entry can be found again after a restore.
            "playlist_items": db.q("""SELECT i.*, t.path FROM playlist_items i JOIN playlists p ON p.id = i.playlist_id
                                      LEFT JOIN tracks t ON t.id = i.track_id WHERE p.device_id = ?""", (d["id"],)),
        }
    h = hashlib.sha1()
    for name in sorted(docs):
        doc = docs[name]
        if name == "devices.json":
            doc = [{k: v for k, v in r.items() if k not in VOLATILE} for r in doc]
        h.update(name.encode() + _dump(doc))
    return {"docs": docs, "fingerprint": h.hexdigest()[:16], "devices": devs}


def art_keys() -> set[str]:
    keys = set()
    for t in ("albums", "tracks"):
        keys |= {r["art"] for r in db.q(f"SELECT DISTINCT art FROM {t} WHERE art != ''")}
    return {k for k in keys if art.path(k).exists()}


def art_bytes() -> int:
    return sum(art.path(k).stat().st_size for k in art_keys())


def _music_files(mp: Path) -> list[tuple[Path, str, int]]:
    """What a backup takes from a DAP: music, playlists, cover images and lyrics,
    as (file, path on the DAP, size). Hidden files and system folders are left out."""
    out = []
    for root, dirs, files in os.walk(mp):
        dirs[:] = sorted(d for d in dirs if not d.startswith(".") and d.lower() not in index.SKIP_DIRS)
        for f in sorted(files):
            if f.startswith(".") or f.endswith(".part"):
                continue
            ext = Path(f).suffix.lower().lstrip(".")
            if not (tags.is_audio(f) or f.lower().endswith(index.PLAYLIST_EXT) or ext in tags.IMAGE_EXT or ext in EXTRA_EXT):
                continue
            full = Path(root) / f
            try:
                out.append((full, full.relative_to(mp).as_posix(), full.stat().st_size))
            except OSError:
                continue
    return out


def _folder_names(devs: list[dict]) -> dict[str, str]:
    """Each DAP's folder in the zip, named so a person unpacking it knows which is which."""
    names, used = {}, set()
    for d in devs:
        base = paths.safe_segment(d["nickname"] or d["model"] or "DAP") or "DAP"
        n = base if base.casefold() not in used else f"{base} ({d['id']})"
        used.add(n.casefold())
        names[d["id"]] = n
    return names


def music_bytes() -> int:
    """How much music a backup made now would hold: what the mounted DAPs carry, by the index."""
    total = 0
    for d in db.q("SELECT id FROM devices"):
        if devices.mountpoint(d["id"]):
            total += db.one("SELECT COALESCE(SUM(size), 0) AS n FROM tracks WHERE device_id = ?", (d["id"],))["n"]
    return total


def _fingerprint(snap: dict, music_ids: list[str], include_art: bool) -> str:
    return hashlib.sha1(f"{snap['fingerprint']}|{','.join(sorted(music_ids))}|{int(include_art)}".encode()).hexdigest()[:16]


def _new_name(kind: str) -> str:
    stamp = datetime.now().strftime("%Y%m%d-%H%M%S")
    name = f"dapdock-{stamp}{'-' + kind if kind else ''}.zip"
    while (BACKUP_DIR / name).exists() or (BACKUP_DIR / f".{name}.part").exists():   # two in the same second
        time.sleep(1)
        stamp = datetime.now().strftime("%Y%m%d-%H%M%S")
        name = f"dapdock-{stamp}{'-' + kind if kind else ''}.zip"
    return name


def create(include_art: bool | None = None, include_music: bool | None = None, kind: str = "", job=None) -> dict:
    """Write a backup. kind: "" (made by hand), "auto" or "restore" (taken before a restore).

    Music comes from the DAPs that are mounted now, with their folder structure
    as it is: files/<DAP name>/<path on the DAP>. Audio and images are stored,
    not deflated: they are compressed already, and storing is fast."""
    if include_art is None:
        include_art = settings.get("backup_art")
    if include_music is None:
        include_music = settings.get("backup_music")
    snap = snapshot()
    folders = _folder_names(snap["devices"])
    music: dict[str, list] = {}
    if include_music:
        for d in snap["devices"]:
            mp = devices.mountpoint(d["id"])
            if mp:
                music[d["id"]] = _music_files(mp)
    keys = sorted(art_keys()) if include_art else []
    total = sum(sz for files in music.values() for _, _, sz in files) + sum(art.path(k).stat().st_size for k in keys)
    free = shutil.disk_usage(BACKUP_DIR).free
    if total + (64 << 20) > free:
        raise BackupError(f"空き容量が足りません（必要 {total / 1e9:.1f} GB · 空き {free / 1e9:.1f} GB）")
    name = _new_name(kind)
    manifest = {
        "format": FORMAT, "app": "DapDock", "created": time.time(), "kind": kind or "manual",
        "fingerprint": _fingerprint(snap, list(music), include_art), "art": len(keys),
        "devices": [{"id": d["id"], "nickname": d["nickname"], "color": d["color"],
                     "albums": len(snap["docs"][f"library/{d['id']}.json"]["albums"]),
                     "tracks": len(snap["docs"][f"library/{d['id']}.json"]["tracks"]),
                     "playlists": len(snap["docs"][f"library/{d['id']}.json"]["playlists"]),
                     # Only DAPs that were mounted have their files in the backup.
                     "folder": f"files/{folders[d['id']]}/" if d["id"] in music else None,
                     "files": len(music.get(d["id"], [])),
                     "bytes": sum(sz for _, _, sz in music.get(d["id"], []))}
                    for d in snap["devices"]],
    }
    tmp = BACKUP_DIR / f".{name}.part"
    done = 0
    try:
        # strict_timestamps=False: files dated before 1980 (common on FAT players) are allowed.
        with zipfile.ZipFile(tmp, "w", zipfile.ZIP_DEFLATED, compresslevel=9, strict_timestamps=False) as z:
            z.writestr("manifest.json", json.dumps(manifest, ensure_ascii=False, indent=1))
            for n, doc in snap["docs"].items():
                z.writestr(n, _dump(doc))
            for k in keys:
                z.write(art.path(k), f"art/{k}.jpg", compress_type=zipfile.ZIP_STORED)
            for dev_id, files in music.items():
                # Nothing else writes to this DAP while its files are being read.
                with jobs.lane_lock(dev_id):
                    for full, rel, sz in files:
                        try:
                            z.write(full, f"files/{folders[dev_id]}/{rel}", compress_type=zipfile.ZIP_STORED)
                        except FileNotFoundError:
                            continue          # removed since the walk
                        done += sz
                        if job:
                            job.progress(done / max(1, total), f"{done / 1e9:.1f} / {total / 1e9:.1f} GB")
        tmp.rename(BACKUP_DIR / name)
    finally:
        tmp.unlink(missing_ok=True)
    db.bump()
    log.info("backup %s (%d bytes)", name, (BACKUP_DIR / name).stat().st_size)
    return info(BACKUP_DIR / name)


def submit_create(kind: str = "", include_art=None, include_music=None):
    """Make a backup in the background (it can take minutes with music)."""
    if any(j["kind"] == "backup" for j in jobs.active("backup")):
        raise BackupError("バックアップを作成中です")
    def run(job):
        create(include_art, include_music, kind, job)
        if kind == "auto":
            prune(int(settings.get("backup_keep")))
    return jobs.submit("backup", "backup", run, title="バックアップ")


def info(p: Path) -> dict:
    try:
        with zipfile.ZipFile(p) as z:
            m = json.loads(z.read("manifest.json"))
    except Exception:
        m = {}
    return {"name": p.name, "size": p.stat().st_size, "created": m.get("created") or p.stat().st_mtime,
            "kind": m.get("kind", "manual"), "devices": m.get("devices", []), "art": m.get("art", 0),
            "fingerprint": m.get("fingerprint", ""), "valid": m.get("format", 0) in range(1, FORMAT + 1),
            "music": sum(d.get("bytes", 0) for d in m.get("devices", []))}


def listing() -> list[dict]:
    out = [info(p) for p in BACKUP_DIR.glob("dapdock-*.zip") if NAME.match(p.name)]
    return sorted(out, key=lambda b: -b["created"])


def file(name: str) -> Path:
    if not NAME.match(name) or not (BACKUP_DIR / name).is_file():
        raise FileNotFoundError(name)
    return BACKUP_DIR / name


def delete(name: str):
    file(name).unlink()
    db.bump()


def prune(keep: int):
    """Keep the newest `keep` automatic backups. Ones made by hand are never removed."""
    autos = [b for b in listing() if b["kind"] in ("auto", "restore")]
    for b in autos[max(1, keep):]:
        (BACKUP_DIR / b["name"]).unlink(missing_ok=True)


def save_upload(fileobj, filename: str) -> str:
    """Keep an uploaded backup next to the others (it is then listed and can be restored)."""
    # Streamed to disk: a backup with music can be larger than memory.
    tmp = BACKUP_DIR / f".upload-{db.new_id()}.part"
    try:
        with open(tmp, "wb") as o:
            shutil.copyfileobj(fileobj, o, 1 << 20)
        try:
            with zipfile.ZipFile(tmp) as z:
                m = json.loads(z.read("manifest.json"))
        except Exception:
            raise BackupError("DapDock のバックアップではありません")
        if m.get("app") != "DapDock" or m.get("format", 0) not in range(1, FORMAT + 1):
            raise BackupError("このバージョンでは読めないバックアップです")
        stamp = datetime.fromtimestamp(m.get("created") or time.time()).strftime("%Y%m%d-%H%M%S")
        name = f"dapdock-{stamp}{'-' + m['kind'] if m.get('kind') in ('auto', 'restore') else ''}.zip"
        if (BACKUP_DIR / name).exists():
            return name                       # the same backup is already here
        tmp.rename(BACKUP_DIR / name)
    finally:
        tmp.unlink(missing_ok=True)
    db.bump()
    return name


def _insert(con, table: str, rows: list[dict], cols: list[str]):
    if not rows:
        return
    use = [c for c in cols if c in rows[0]]
    con.executemany(f"INSERT INTO {table} ({', '.join(use)}) VALUES ({', '.join('?' * len(use))})",
                    [tuple(r.get(c) for c in use) for r in rows])


def restore(name: str) -> dict:
    """Bring back settings, registrations and indexes from a backup.

    DAPs in the backup replace their current state here; DAPs registered
    since then are left alone. Nothing on the DAPs is touched now."""
    p = file(name)
    if jobs.active():
        raise BackupError("処理中のジョブが終わってから戻してください")
    with zipfile.ZipFile(p) as z:
        m = json.loads(z.read("manifest.json"))
        if m.get("format", 0) not in range(1, FORMAT + 1):
            raise BackupError("このバージョンでは読めないバックアップです")
        sets = json.loads(z.read("settings.json"))
        devs = json.loads(z.read("devices.json"))
        libs = {d["id"]: json.loads(z.read(f"library/{d['id']}.json")) for d in devs}
        arts = [n for n in z.namelist() if n.startswith("art/") and n.endswith(".jpg")]
        for n in arts:
            key = Path(n).stem
            if key.isalnum() and not art.path(key).exists():
                art.restore(key, z.read(n))
    # The safety copy only needs what a restore replaces: no music (a restore never deletes files).
    safety = create(include_art=False, include_music=False, kind="restore")
    cols = {t: db.columns(t) for t in ("devices", *LIBRARY_TABLES)}
    with db.tx() as con:
        con.execute("DELETE FROM settings")
        con.executemany("INSERT INTO settings (key, value) VALUES (?, ?)",
                        [(k, json.dumps(v)) for k, v in sets.items() if k in settings.DEFAULTS])
        for d in devs:
            # The same DAP registered again after the data was lost: the backup's entry wins.
            con.execute("DELETE FROM devices WHERE id != ? AND fs_uuid = ? AND COALESCE(usb_serial, '') = COALESCE(?, '')",
                        (d["id"], d.get("fs_uuid"), d.get("usb_serial")))
            use = [c for c in cols["devices"] if c in d and c != "id"]
            con.execute(f"""INSERT INTO devices (id, {', '.join(use)}) VALUES (?, {', '.join('?' * len(use))})
                            ON CONFLICT(id) DO UPDATE SET {', '.join(f'{c} = excluded.{c}' for c in use)}""",
                        (d["id"], *(d[c] for c in use)))
            con.execute("DELETE FROM playlists WHERE device_id = ?", (d["id"],))
            con.execute("DELETE FROM albums WHERE device_id = ?", (d["id"],))   # tracks go with them
            lib = libs[d["id"]]
            _insert(con, "albums", lib["albums"], cols["albums"])
            _insert(con, "tracks", lib["tracks"], cols["tracks"])
            _insert(con, "playlists", [{**pl, "restored": 1, "mtime": 0} for pl in lib["playlists"]], cols["playlists"])
            items = [{**it, "raw": it.get("raw") or ("/" + it["path"] if it.get("path") else "")}
                     for it in lib["playlist_items"]]
            _insert(con, "playlist_items", items, [c for c in cols["playlist_items"]])
    # Mounted DAPs: put back the music they no longer have, then read them again,
    # so the index matches their files and missing playlists are written back.
    devices.scan()
    folders = {d["id"]: d.get("folder") for d in m.get("devices", [])}
    for d in devs:
        mp = devices.mountpoint(d["id"])
        if not mp:
            continue
        if folders.get(d["id"]):
            submit_write_back(name, d["id"], d["id"])
        else:
            devices.request_scan(d["id"], mp)
    log.info("restored %s (safety copy %s)", name, safety["name"])
    return {"ok": True, "safety": safety["name"]}


def _safe_rel(rel: str) -> str | None:
    parts = [p for p in rel.split("/") if p not in ("", ".")]
    if not parts or any(p == ".." for p in parts) or ":" in parts[0]:
        return None
    return "/".join(parts)


def write_back(job, name: str, source_id: str, target_id: str) -> dict:
    """Copy one DAP's music from a backup onto a mounted DAP, in the same folders.
    Only adds: files the DAP already has are left as they are."""
    mp = devices.mountpoint(target_id)
    if not mp:
        raise BackupError("書き戻す DAP がマウントされていません")
    with zipfile.ZipFile(file(name)) as z:
        m = json.loads(z.read("manifest.json"))
        folder = next((d.get("folder") for d in m.get("devices", []) if d["id"] == source_id), None)
        if not folder:
            raise BackupError("このバックアップにはその DAP の音楽が入っていません")
        entries = [i for i in z.infolist() if i.filename.startswith(folder) and not i.is_dir()]
        total = sum(i.file_size for i in entries) or 1
        done = copied = 0
        for i in entries:
            rel = _safe_rel(i.filename[len(folder):])
            done += i.file_size
            if not rel:
                continue
            dst = mp / rel
            if not dst.exists():
                dst.parent.mkdir(parents=True, exist_ok=True)
                part = dst.with_name(dst.name + ".part")
                with z.open(i) as src, open(part, "wb") as o:
                    shutil.copyfileobj(src, o, 1 << 20)
                os.replace(part, dst)
                copied += 1
            job.progress(done / total * 0.9, f"{copied} / {len(entries)}")
    index.scan(target_id, mp, None)
    return {"copied": copied}


def submit_write_back(name: str, source_id: str, target_id: str):
    file(name)
    target = db.one("SELECT nickname FROM devices WHERE id = ?", (target_id,))
    return jobs.submit(target_id, "restore", lambda j: write_back(j, name, source_id, target_id),
                       device_id=target_id, title=f"{target['nickname'] if target else ''} に書き戻す")


# ------------------------------------------------------------------ schedule

_last_check_rev = -1


def _due() -> bool:
    every = INTERVALS.get(settings.get("backup_interval"))
    if not every:
        return False
    autos = [b for b in listing() if b["kind"] == "auto"]
    return not autos or time.time() - autos[0]["created"] >= every


def tick():
    """Make an automatic backup when one is due and something changed since the last."""
    global _last_check_rev
    if not _due() or db.rev == _last_check_rev:
        return
    _last_check_rev = db.rev
    if jobs.active("backup"):
        return
    latest = listing()
    music_ids = [d["id"] for d in db.q("SELECT id FROM devices") if devices.mountpoint(d["id"])] if settings.get("backup_music") else []
    if latest and latest[0]["fingerprint"] == _fingerprint(snapshot(), music_ids, settings.get("backup_art")):
        return
    submit_create(kind="auto")


def start_scheduler():
    def loop():
        time.sleep(60)
        while True:
            try:
                tick()
            except Exception as e:
                log.warning("automatic backup failed: %s", e)
            time.sleep(600)
    threading.Thread(target=loop, daemon=True, name="backup").start()
