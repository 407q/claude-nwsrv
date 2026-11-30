"""Backups: everything DapDock knows, without the music.

A backup is one zip of JSON files: the app settings, every registered DAP
with its settings, and each DAP's index (albums, tracks with their tags and
paths, playlists). Artwork can be included. Audio files are never copied:
they live on the DAPs, and the tray is a temporary place.

    manifest.json           format, time, counts, fingerprint
    settings.json
    devices.json
    library/<device>.json   albums, tracks, playlists, playlist_items
    art/<key>.jpg           only when artwork is included

A typical library (a few thousand tracks) makes a backup of a few hundred KB.

Restoring brings back the registrations, settings and indexes, so DAPs are
recognised again with their names and colours and can be browsed while
disconnected. Playlists that a DAP no longer has are written back to it the
next time it is mounted. A safety backup is taken before every restore.
"""
import hashlib
import io
import json
import logging
import re
import threading
import time
import zipfile
from datetime import datetime
from pathlib import Path

from . import art, db, devices, jobs, settings
from .config import BACKUP_DIR

log = logging.getLogger("dapdock.backup")

FORMAT = 1
NAME = re.compile(r"^dapdock-\d{8}-\d{6}(-[a-z]+)?\.zip$")
# Change on their own all the time; kept in the backup, left out of the fingerprint.
VOLATILE = {"last_seen", "usage_total", "usage_used", "scanned_at"}
INTERVALS = {"daily": 86400, "weekly": 7 * 86400}
LIBRARY_TABLES = ("albums", "tracks", "playlists", "playlist_items")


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


def create(include_art: bool | None = None, kind: str = "") -> dict:
    """Write a backup. kind: "" (made by hand), "auto" or "restore" (taken before a restore)."""
    if include_art is None:
        include_art = settings.get("backup_art")
    snap = snapshot()
    stamp = datetime.now().strftime("%Y%m%d-%H%M%S")
    name = f"dapdock-{stamp}{'-' + kind if kind else ''}.zip"
    while (BACKUP_DIR / name).exists():          # two in the same second
        time.sleep(1)
        stamp = datetime.now().strftime("%Y%m%d-%H%M%S")
        name = f"dapdock-{stamp}{'-' + kind if kind else ''}.zip"
    keys = sorted(art_keys()) if include_art else []
    manifest = {
        "format": FORMAT, "app": "DapDock", "created": time.time(), "kind": kind or "manual",
        "fingerprint": snap["fingerprint"], "art": len(keys),
        "devices": [{"id": d["id"], "nickname": d["nickname"], "color": d["color"],
                     "albums": len(snap["docs"][f"library/{d['id']}.json"]["albums"]),
                     "tracks": len(snap["docs"][f"library/{d['id']}.json"]["tracks"]),
                     "playlists": len(snap["docs"][f"library/{d['id']}.json"]["playlists"])}
                    for d in snap["devices"]],
    }
    tmp = BACKUP_DIR / f".{name}.part"
    with zipfile.ZipFile(tmp, "w", zipfile.ZIP_DEFLATED, compresslevel=9) as z:
        z.writestr("manifest.json", json.dumps(manifest, ensure_ascii=False, indent=1))
        for n, doc in snap["docs"].items():
            z.writestr(n, _dump(doc))
        for k in keys:
            # Already JPEG: storing beats deflating.
            z.write(art.path(k), f"art/{k}.jpg", compress_type=zipfile.ZIP_STORED)
    tmp.rename(BACKUP_DIR / name)
    db.bump()
    log.info("backup %s (%d bytes)", name, (BACKUP_DIR / name).stat().st_size)
    return info(BACKUP_DIR / name)


def info(p: Path) -> dict:
    try:
        with zipfile.ZipFile(p) as z:
            m = json.loads(z.read("manifest.json"))
    except Exception:
        m = {}
    return {"name": p.name, "size": p.stat().st_size, "created": m.get("created") or p.stat().st_mtime,
            "kind": m.get("kind", "manual"), "devices": m.get("devices", []), "art": m.get("art", 0),
            "fingerprint": m.get("fingerprint", ""), "valid": m.get("format", 0) in range(1, FORMAT + 1)}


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
    data = fileobj.read()
    try:
        with zipfile.ZipFile(io.BytesIO(data)) as z:
            m = json.loads(z.read("manifest.json"))
    except Exception:
        raise BackupError("DapDock のバックアップではありません")
    if m.get("app") != "DapDock" or m.get("format", 0) not in range(1, FORMAT + 1):
        raise BackupError("このバージョンでは読めないバックアップです")
    stamp = datetime.fromtimestamp(m.get("created") or time.time()).strftime("%Y%m%d-%H%M%S")
    name = f"dapdock-{stamp}{'-' + m['kind'] if m.get('kind') in ('auto', 'restore') else ''}.zip"
    (BACKUP_DIR / name).write_bytes(data)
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
    safety = create(include_art=False, kind="restore")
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
    # Mounted DAPs: read them again now, so the index matches their files and
    # missing playlists are written back.
    devices.scan()
    for d in devs:
        mp = devices.mountpoint(d["id"])
        if mp:
            devices.request_scan(d["id"], mp)
    log.info("restored %s (safety copy %s)", name, safety["name"])
    return {"ok": True, "safety": safety["name"]}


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
    latest = listing()
    if latest and latest[0]["fingerprint"] == snapshot()["fingerprint"]:
        return
    create(kind="auto")
    prune(int(settings.get("backup_keep")))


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
