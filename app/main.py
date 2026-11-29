"""HTTP API and static web UI."""
import logging
import shutil
import tempfile
from contextlib import asynccontextmanager
from pathlib import Path

from fastapi import Body, FastAPI, File, Form, HTTPException, Request, UploadFile
from fastapi.responses import FileResponse, JSONResponse, Response
from fastapi.staticfiles import StaticFiles

from . import art, cd, db, devices, jobs, online, ops, paths, settings, tray
from .config import DATA_DIR, STAGING_DIR, WEB_DIR

logging.basicConfig(level=logging.INFO, format="%(asctime)s %(name)s %(levelname)s %(message)s")
db.init()


@asynccontextmanager
async def lifespan(_app):
    devices.scan()
    devices.start_monitor()
    yield


app = FastAPI(title="DapDock", lifespan=lifespan)


@app.exception_handler(ops.NotMounted)
def _not_mounted(_req: Request, _exc):
    return JSONResponse({"detail": "デバイスがマウントされていません"}, status_code=409)


def _404(what="not found"):
    raise HTTPException(404, what)


def _image(file: UploadFile | None, url: str | None) -> bytes:
    if file is not None:
        return file.file.read()
    if url:
        try:
            return online.fetch_image(url)
        except Exception as e:
            raise HTTPException(400, str(e))
    raise HTTPException(400, "no image")


# ------------------------------------------------------------------ state & settings

@app.get("/api/state")
def state():
    """Everything that changes on its own; the UI polls this."""
    return {"devices": devices.listing(), "jobs": jobs.listing(), "cd": cd.status(),
            "rev": db.rev, "tray": db.one("SELECT COUNT(*) AS n FROM stage_albums")["n"]}


@app.get("/api/settings")
def get_settings():
    data = settings.get_all()
    usage = shutil.disk_usage(DATA_DIR)
    tray_bytes = sum(p.stat().st_size for p in STAGING_DIR.rglob("*") if p.is_file())
    return {**data, "_info": {"data_dir": str(DATA_DIR), "free": usage.free, "tray_bytes": tray_bytes,
                              "cd_drive": cd.drive_present(), "version": "0.2"}}


@app.patch("/api/settings")
def patch_settings(body: dict = Body(...)):
    settings.update(body)
    return get_settings()


# ------------------------------------------------------------------ devices

@app.post("/api/devices")
def register_device(key: str = Body(..., embed=True)):
    try:
        return {"id": devices.register(key)}
    except KeyError:
        _404("volume disappeared")


DEVICE_FIELDS = {"nickname", "color", "music_root", "path_template", "automount",
                 "playlist_dir", "playlist_sep", "organize"}


@app.patch("/api/devices/{device_id}")
def patch_device(device_id: str, body: dict = Body(...)):
    for k in ("automount", "organize"):
        if k in body:
            body[k] = 1 if body[k] else 0
    for k in ("music_root", "playlist_dir"):
        if k in body:
            body[k] = "/".join(p for p in str(body[k]).replace("\\", "/").split("/") if p.strip())
    if "playlist_sep" in body and body["playlist_sep"] not in ("/", "\\"):
        del body["playlist_sep"]
    db.update("devices", device_id, body, DEVICE_FIELDS)
    return {"ok": True}


@app.delete("/api/devices/{device_id}")
def delete_device(device_id: str):
    devices.forget(device_id)
    return {"ok": True}


@app.post("/api/devices/{device_id}/mount")
def mount_device(device_id: str):
    try:
        devices.mount(device_id)
    except KeyError:
        _404("not connected")
    except RuntimeError as e:
        raise HTTPException(500, str(e))
    return {"ok": True}


@app.post("/api/devices/{device_id}/unmount")
def unmount_device(device_id: str):
    if jobs.active(device_id):
        raise HTTPException(409, "処理中です")
    try:
        with jobs.lane_lock(device_id):
            devices.unmount(device_id)
    except KeyError:
        _404("not connected")
    except RuntimeError as e:
        raise HTTPException(500, str(e))
    return {"ok": True}


@app.post("/api/devices/{device_id}/scan")
def rescan(device_id: str):
    mp = ops.mountpoint(device_id)
    devices.request_scan(device_id, mp)
    return {"ok": True}


@app.post("/api/devices/{device_id}/preview")
def preview_paths(device_id: str, body: dict = Body(...)):
    dev = db.one("SELECT * FROM devices WHERE id = ?", (device_id,)) or {}
    dev = {**dev, **{k: v for k, v in body.items() if k in ("music_root", "path_template")}}
    a = db.one("SELECT * FROM albums WHERE device_id = ? ORDER BY updated_at DESC LIMIT 1", (device_id,))
    if a:
        trs = db.q("SELECT * FROM tracks WHERE album_id = ? ORDER BY disc, track LIMIT 2", (a["id"],))
    else:
        a = {"title": "Album", "albumartist": "Artist", "year": "2024", "genre": ""}
        trs = [{"disc": 1, "track": 1, "title": "Title", "artist": "", "path": "x.flac"}]
    dt = max(t["disc"] for t in trs)
    return {"paths": [paths.render(dev, a, t, Path(t["path"]).suffix.lstrip(".") or "flac", dt) for t in trs]}


# ------------------------------------------------------------------ library (per device)

@app.get("/api/devices/{device_id}/albums")
def list_albums(device_id: str):
    return db.q("""SELECT a.*, COUNT(t.id) AS track_count, COALESCE(SUM(t.duration), 0) AS duration,
                   GROUP_CONCAT(DISTINCT t.codec) AS codecs
                   FROM albums a JOIN tracks t ON t.album_id = a.id WHERE a.device_id = ?
                   GROUP BY a.id ORDER BY a.albumartist COLLATE NOCASE, a.year, a.title COLLATE NOCASE""",
                (device_id,))


@app.get("/api/albums/{album_id}")
def get_album(album_id: str):
    return ops.album(album_id) or _404()


@app.patch("/api/albums/{album_id}")
def patch_album(album_id: str, body: dict = Body(...)):
    db.one("SELECT id FROM albums WHERE id = ?", (album_id,)) or _404()
    return ops.album(ops.patch_album(album_id, body))


@app.delete("/api/albums/{album_id}")
def delete_album(album_id: str):
    ops.delete_albums([album_id])
    return {"ok": True}


@app.post("/api/albums/delete")
def delete_albums(ids: list[str] = Body(..., embed=True)):
    ops.delete_albums(ids)
    return {"ok": True}


@app.get("/api/tracks/{track_id}")
def get_track(track_id: str):
    return ops.track(track_id) or _404()


@app.patch("/api/tracks/{track_id}")
def patch_track(track_id: str, body: dict = Body(...)):
    db.one("SELECT id FROM tracks WHERE id = ?", (track_id,)) or _404()
    album_id = ops.patch_track(track_id, body)
    return {"album": ops.album(album_id), "track": ops.track(track_id)}


@app.delete("/api/tracks/{track_id}")
def delete_track(track_id: str):
    t = db.one("SELECT album_id FROM tracks WHERE id = ?", (track_id,)) or _404()
    ops.delete_tracks([track_id])
    return ops.album(t["album_id"]) or {"deleted": True}


@app.put("/api/albums/{album_id}/art")
def put_album_art(album_id: str, file: UploadFile | None = File(None), url: str | None = Form(None)):
    db.one("SELECT id FROM albums WHERE id = ?", (album_id,)) or _404()
    try:
        return ops.album(ops.set_album_art(album_id, _image(file, url)))
    except (HTTPException, ops.NotMounted):
        raise
    except Exception as e:
        raise HTTPException(400, f"unreadable image: {e}")


@app.delete("/api/albums/{album_id}/art")
def delete_album_art(album_id: str):
    return ops.album(ops.set_album_art(album_id, None))


@app.put("/api/tracks/{track_id}/art")
def put_track_art(track_id: str, file: UploadFile | None = File(None), url: str | None = Form(None)):
    try:
        aid = ops.set_track_art(track_id, _image(file, url))
    except (HTTPException, ops.NotMounted):
        raise
    except Exception as e:
        raise HTTPException(400, f"unreadable image: {e}")
    return {"album": ops.album(aid), "track": ops.track(track_id)}


@app.delete("/api/tracks/{track_id}/art")
def delete_track_art(track_id: str):
    aid = ops.set_track_art(track_id, None)
    return {"album": ops.album(aid), "track": ops.track(track_id)}


_CACHE = {"Cache-Control": "public, max-age=31536000, immutable"}


@app.get("/api/art/{key}/{kind}")
def get_art(key: str, kind: str):
    if not key.isalnum() or kind not in ("cover", "thumb"):
        _404()
    p = art.path(key, kind)
    return FileResponse(p, headers=_CACHE) if p.exists() else Response(status_code=404)


@app.get("/api/art/search")
def art_search(artist: str = "", album: str = ""):
    return online.search_art(artist, album)


# ------------------------------------------------------------------ playlists

@app.get("/api/devices/{device_id}/playlists")
def list_playlists(device_id: str):
    return db.q("""SELECT p.*, COUNT(i.pos) AS count, COALESCE(SUM(t.duration), 0) AS duration,
                   SUM(CASE WHEN i.pos IS NOT NULL AND i.track_id IS NULL THEN 1 ELSE 0 END) AS missing
                   FROM playlists p LEFT JOIN playlist_items i ON i.playlist_id = p.id
                   LEFT JOIN tracks t ON t.id = i.track_id
                   WHERE p.device_id = ? GROUP BY p.id ORDER BY p.name COLLATE NOCASE""", (device_id,))


@app.post("/api/devices/{device_id}/playlists")
def create_playlist(device_id: str, body: dict = Body(...)):
    pid = ops.create_playlist(device_id, body.get("name", ""), body.get("track_ids") or [], body.get("album_ids") or [])
    return ops.playlist(pid)


@app.get("/api/playlists/{pid}")
def get_playlist(pid: str):
    return ops.playlist(pid) or _404()


@app.patch("/api/playlists/{pid}")
def patch_playlist(pid: str, body: dict = Body(...)):
    db.one("SELECT id FROM playlists WHERE id = ?", (pid,)) or _404()
    ops.patch_playlist(pid, body.get("name"), body.get("order"))
    return ops.playlist(pid)


@app.post("/api/playlists/{pid}/items")
def add_items(pid: str, body: dict = Body(...)):
    db.one("SELECT id FROM playlists WHERE id = ?", (pid,)) or _404()
    ops.add_to_playlist(pid, body.get("track_ids") or [], body.get("album_ids") or [])
    return ops.playlist(pid)


@app.delete("/api/playlists/{pid}")
def delete_playlist(pid: str):
    db.one("SELECT id FROM playlists WHERE id = ?", (pid,)) or _404()
    ops.delete_playlist(pid)
    return {"ok": True}


# ------------------------------------------------------------------ transfer between DAPs

@app.post("/api/transfer")
def transfer(body: dict = Body(...)):
    src, dst = body.get("from"), body.get("to")
    if not src or not dst or src == dst:
        raise HTTPException(400, "from/to")
    ops.mountpoint(src)
    ops.mountpoint(dst)
    return ops.submit_transfer(src, dst, body.get("albums") or [], body.get("tracks") or [], body.get("playlists") or [])


# ------------------------------------------------------------------ tray (upload staging)

@app.post("/api/upload")
def upload(files: list[UploadFile] = File(...), paths_: list[str] = Form(default=[], alias="paths")):
    tmp = Path(tempfile.mkdtemp(prefix="up-", dir=DATA_DIR))
    try:
        items = []
        for i, f in enumerate(files):
            rel = (paths_[i] if i < len(paths_) and paths_[i] else f.filename or f"file{i}").lstrip("/")
            dst = tmp / f"{i:05}{Path(rel).suffix.lower()}"
            with open(dst, "wb") as o:
                shutil.copyfileobj(f.file, o, 1 << 20)
            items.append((rel, dst))
        return {"albums": tray.ingest(items)}
    finally:
        shutil.rmtree(tmp, ignore_errors=True)


@app.get("/api/tray")
def tray_list():
    return tray.listing()


@app.get("/api/tray/{aid}")
def tray_get(aid: str):
    return tray.get(aid) or _404()


@app.patch("/api/tray/{aid}")
def tray_patch(aid: str, body: dict = Body(...)):
    tray.patch_album(aid, body)
    return tray.get(aid) or _404()


@app.delete("/api/tray/{aid}")
def tray_delete(aid: str):
    tray.delete_album(aid)
    return {"ok": True}


@app.patch("/api/tray/tracks/{tid}")
def tray_patch_track(tid: str, body: dict = Body(...)):
    t = db.one("SELECT album_id FROM stage_tracks WHERE id = ?", (tid,)) or _404()
    tray.patch_track(tid, body)
    return tray.get(t["album_id"])


@app.delete("/api/tray/tracks/{tid}")
def tray_delete_track(tid: str):
    t = db.one("SELECT album_id FROM stage_tracks WHERE id = ?", (tid,)) or _404()
    tray.delete_track(tid)
    return tray.get(t["album_id"])


@app.put("/api/tray/{aid}/art")
def tray_art(aid: str, file: UploadFile | None = File(None), url: str | None = Form(None)):
    try:
        tray.set_art(aid, _image(file, url))
    except HTTPException:
        raise
    except Exception as e:
        raise HTTPException(400, f"unreadable image: {e}")
    return tray.get(aid)


@app.delete("/api/tray/{aid}/art")
def tray_art_delete(aid: str):
    tray.set_art(aid, None)
    return tray.get(aid)


@app.put("/api/tray/tracks/{tid}/art")
def tray_track_art(tid: str, file: UploadFile | None = File(None), url: str | None = Form(None)):
    t = db.one("SELECT album_id FROM stage_tracks WHERE id = ?", (tid,)) or _404()
    tray.set_track_art(tid, _image(file, url))
    return tray.get(t["album_id"])


@app.delete("/api/tray/tracks/{tid}/art")
def tray_track_art_delete(tid: str):
    t = db.one("SELECT album_id FROM stage_tracks WHERE id = ?", (tid,)) or _404()
    tray.set_track_art(tid, None)
    return tray.get(t["album_id"])


@app.post("/api/tray/{aid}/commit")
def tray_commit(aid: str, device: str = Body(..., embed=True)):
    ops.mountpoint(device)
    return tray.commit(aid, device)


@app.delete("/api/jobs/{job_id}")
def dismiss_job(job_id: str):
    jobs.dismiss(job_id)
    return {"ok": True}


# ------------------------------------------------------------------ CD

@app.post("/api/cd/rip")
def cd_rip(body: dict = Body(...)):
    if jobs.active("cd"):
        raise HTTPException(409, "busy")
    return cd.rip(body.get("meta") or {}, body.get("device"))


@app.post("/api/cd/eject")
def cd_eject():
    if jobs.active("cd"):
        raise HTTPException(409, "busy")
    try:
        cd.eject()
    except OSError as e:
        raise HTTPException(500, str(e))
    return {"ok": True}


app.mount("/", StaticFiles(directory=WEB_DIR, html=True), name="web")
