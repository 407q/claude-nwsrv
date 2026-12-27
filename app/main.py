"""HTTP API and static web UI."""
import logging
import shutil
import tempfile
from contextlib import asynccontextmanager
from pathlib import Path

from fastapi import Body, FastAPI, File, Form, HTTPException, Request, UploadFile
from fastapi.responses import FileResponse, JSONResponse, Response, StreamingResponse
from fastapi.staticfiles import StaticFiles

from . import art, backup, cd, db, devices, hub, index, jobs, loudness, online, ops, paths, search, settings, transcode, tray, uevent
from .config import BACKUP_DIR, DATA_DIR, STAGING_DIR, WEB_DIR

VERSION = "0.3"
logging.basicConfig(level=logging.INFO, format="%(asctime)s %(name)s %(levelname)s %(message)s")
db.init()


@asynccontextmanager
async def lifespan(_app):
    db.on_change = hub.poke
    hub.start(state)
    uevent.start()
    devices.scan()
    devices.reread_stale()
    devices.start_monitor()
    cd.start_watcher()
    backup.start_scheduler()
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
    """Everything that changes on its own. The UI gets it pushed through
    /api/events; this is the same thing on request."""
    return {"devices": devices.listing(), "jobs": jobs.listing(), "cd": cd.status(),
            "rev": db.rev, "tray": db.one("SELECT COUNT(*) AS n FROM stage_albums")["n"]}


@app.get("/api/events")
def events():
    """Server-Sent Events: the state above, sent again whenever it changes."""
    return StreamingResponse(hub.stream(), media_type="text/event-stream",
                             headers={"Cache-Control": "no-cache", "X-Accel-Buffering": "no"})


@app.get("/api/settings")
def get_settings():
    data = settings.get_all()
    usage = shutil.disk_usage(DATA_DIR)
    tray_bytes = sum(p.stat().st_size for p in STAGING_DIR.rglob("*") if p.is_file())
    return {**data, "_info": {"data_dir": str(DATA_DIR), "free": usage.free, "tray_bytes": tray_bytes,
                              "cd_drive": cd.drive_present(), "version": VERSION,
                              "art_bytes": backup.art_bytes(), **backup.music_sizes(),
                              "backup_dir": str(BACKUP_DIR), "backup_free": shutil.disk_usage(BACKUP_DIR).free}}


@app.patch("/api/settings")
def patch_settings(body: dict = Body(...)):
    settings.update(body)
    return get_settings()


# ------------------------------------------------------------------ devices

DEVICE_FIELDS = {"nickname", "color", "music_root", "path_template", "automount", "default_format",
                 "convert_uploads", "playlist_dir", "playlist_sep", "playlist_ext", "playlist_enc", "playlist_paths",
                 "playable", "backup_music"}
PLAYLIST_FORMAT = {"playlist_dir", "playlist_sep", "playlist_ext", "playlist_enc", "playlist_paths"}
CHOICES = {"playlist_sep": ("/", "\\"), "playlist_ext": ("m3u8", "m3u"),
           "playlist_enc": ("utf-8", "utf-8-sig", "cp932"), "playlist_paths": ("relative", "absolute")}


def _clean_device(body: dict) -> dict:
    body = {k: v for k, v in body.items() if k in DEVICE_FIELDS}
    for k in ("automount", "convert_uploads", "backup_music"):
        if k in body:
            body[k] = 1 if body[k] else 0
    for k in ("music_root", "playlist_dir"):
        if k in body:
            body[k] = "/".join(p for p in str(body[k]).replace("\\", "/").split("/") if p.strip())
    for k, ok in CHOICES.items():
        if k in body and body[k] not in ok:
            del body[k]
    if "default_format" in body:
        body["default_format"] = transcode.normalize(body["default_format"])
    if "playable" in body:
        body["playable"] = transcode.store_playable(body["playable"])
    return body


@app.post("/api/devices")
def register_device(body: dict = Body(...)):
    try:
        return {"id": devices.register(body.get("key", ""), _clean_device(body))}
    except KeyError:
        _404("volume disappeared")
    except RuntimeError as e:
        raise HTTPException(409, str(e))


@app.patch("/api/devices/{device_id}")
def patch_device(device_id: str, body: dict = Body(...)):
    before = db.one("SELECT * FROM devices WHERE id = ?", (device_id,)) or _404()
    body = _clean_device(body)
    db.update("devices", device_id, body, DEVICE_FIELDS)
    # Playlist format changed: rewrite the files now so the DAP sees the new form.
    if any(k in PLAYLIST_FORMAT and body[k] != before[k] for k in body) and devices.mountpoint(device_id):
        ops.relayout_playlists(device_id)
    return {"ok": True}


@app.post("/api/devices/{device_id}/reorganize/preview")
def reorganize_preview(device_id: str, body: dict = Body(default={})):
    """How many tracks would move with this root/template (shown instead of an explanation)."""
    dev = db.one("SELECT * FROM devices WHERE id = ?", (device_id,)) or _404()
    dev = {**dev, **{k: v for k, v in body.items() if k in ("music_root", "path_template")}}
    return {"moves": ops.count_moves(dev)}


@app.post("/api/devices/{device_id}/reorganize")
def reorganize(device_id: str):
    ops.mountpoint(device_id)
    return ops.submit_reorganize(device_id)


@app.get("/api/formats")
def formats():
    return transcode.catalog()



@app.delete("/api/devices/{device_id}")
def delete_device(device_id: str):
    loudness.stop_device(device_id)
    devices.forget(device_id)
    return {"ok": True}


@app.post("/api/devices/{device_id}/mount")
def mount_device(device_id: str):
    """Mounts this volume and the others in the same DAP."""
    try:
        for i in devices.body(device_id):
            if not devices.mountpoint(i):
                devices.mount(i)
    except KeyError:
        _404("not connected")
    except RuntimeError as e:
        raise HTTPException(500, str(e))
    return {"ok": True}


@app.post("/api/devices/{device_id}/unmount")
def unmount_device(device_id: str):
    """Unmounts all of the DAP this volume is in: the cable cannot be pulled for one of them only."""
    try:
        ids = [i for i in devices.body(device_id) if devices.mountpoint(i)]
        if any(jobs.active(i) for i in ids):
            raise HTTPException(409, "処理中です")
        for i in ids:
            loudness.stop_device(i)
        for i in ids:
            with jobs.lane_lock(i):
                devices.unmount(i)
    except KeyError:
        _404("not connected")
    except RuntimeError as e:
        raise HTTPException(500, str(e))
    return {"unmounted": len(ids)}


@app.post("/api/devices/{device_id}/measure")
def measure_device(device_id: str):
    ops.mountpoint(device_id)
    return loudness.submit_device(device_id)


@app.delete("/api/devices/{device_id}/measure")
def measure_stop(device_id: str):
    loudness.stop_device(device_id)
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
        a = ops.album_for_paths(a)   # the same rule as writing: compilations under Various Artists
    else:
        a = {"title": "Album", "albumartist": "Artist", "year": "2024", "genre": ""}
        trs = [{"disc": 1, "track": 1, "title": "Title", "artist": "", "path": "x.flac"}]
    dt = max(t["disc"] for t in trs)
    return {"paths": [paths.render(dev, a, t, Path(t["path"]).suffix.lstrip(".") or "flac", dt) for t in trs]}


# ------------------------------------------------------------------ library (per device)

def _label(albumartist, artists):
    return index.artist_label(albumartist, artists, settings.get("compilation_label"))


def _with_label(a: dict, artists) -> dict:
    names = [x for x in dict.fromkeys(artists) if x]
    a["display_artist"] = _label(a["albumartist"], names)
    a["compilation"] = not a["albumartist"] and len(names) > 1
    return a


@app.get("/api/devices/{device_id}/albums")
def list_albums(device_id: str):
    albums = db.q("""SELECT a.*, COUNT(t.id) AS track_count, COALESCE(SUM(t.duration), 0) AS duration,
                     GROUP_CONCAT(DISTINCT t.codec) AS codecs
                     FROM albums a JOIN tracks t ON t.album_id = a.id WHERE a.device_id = ?
                     GROUP BY a.id""", (device_id,))
    artists = {}
    for r in db.q("SELECT album_id, artist FROM tracks WHERE device_id = ? ORDER BY disc, track", (device_id,)):
        artists.setdefault(r["album_id"], []).append(r["artist"])
    out = []
    for a in albums:
        names = artists.get(a["id"], [])
        a = _with_label(a, names)
        # Everyone who performs on the album, so the artist view can list the
        # compilations and guest spots a person appears on, not only their own albums.
        people = [p for n in [a["albumartist"], *names] for p in index.split_artists(n)]
        a["artists"] = [p for p in dict.fromkeys(people) if p != a["display_artist"]]
        out.append(a)
    out.sort(key=lambda a: (a["display_artist"].casefold(), a["year"], a["title"].casefold()))
    return out


@app.get("/api/devices/{device_id}/search")
def search_library(device_id: str, q: str = ""):
    return search.search(device_id, q)


@app.get("/api/devices/{device_id}/tracks")
def list_tracks(device_id: str):
    return db.q("""SELECT t.id, t.album_id, t.disc, t.track, t.title, t.artist, t.composer, t.duration, t.codec,
                   t.sample_rate, t.bits, t.art, a.title AS album, a.albumartist, a.genre, a.year, a.art AS album_art
                   FROM tracks t JOIN albums a ON a.id = t.album_id WHERE t.device_id = ?
                   ORDER BY a.albumartist COLLATE NOCASE, a.title COLLATE NOCASE, t.disc, t.track""", (device_id,))


@app.get("/api/albums/{album_id}")
def get_album(album_id: str):
    a = ops.album(album_id) or _404()
    return _with_label(a, [t["artist"] for t in a["tracks"]])


@app.post("/api/albums/{album_id}/convert")
def convert_album(album_id: str, body: dict = Body(...)):
    a = ops.album(album_id) or _404()
    ops.mountpoint(a["device_id"])
    return ops.submit_convert([t["id"] for t in a["tracks"]], body.get("format", ""), a["title"])


@app.post("/api/tracks/{track_id}/convert")
def convert_track(track_id: str, body: dict = Body(...)):
    t = db.one("SELECT * FROM tracks WHERE id = ?", (track_id,)) or _404()
    ops.mountpoint(t["device_id"])
    return ops.submit_convert([track_id], body.get("format", ""), t["title"])


@app.patch("/api/albums/{album_id}")
def patch_album(album_id: str, body: dict = Body(...)):
    db.one("SELECT id FROM albums WHERE id = ?", (album_id,)) or _404()
    return get_album(ops.patch_album(album_id, body))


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
    return {"album": get_album(album_id), "track": ops.track(track_id)}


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
    out = db.q("""SELECT p.*, COUNT(i.pos) AS count, COALESCE(SUM(t.duration), 0) AS duration,
                  SUM(CASE WHEN i.pos IS NOT NULL AND i.track_id IS NULL THEN 1 ELSE 0 END) AS missing
                  FROM playlists p LEFT JOIN playlist_items i ON i.playlist_id = p.id
                  LEFT JOIN tracks t ON t.id = i.track_id
                  WHERE p.device_id = ? GROUP BY p.id ORDER BY p.name COLLATE NOCASE""", (device_id,))
    for p in out:
        arts = db.q("""SELECT a.art FROM playlist_items i JOIN tracks t ON t.id = i.track_id
                       JOIN albums a ON a.id = t.album_id WHERE i.playlist_id = ? AND a.art != ''
                       ORDER BY i.pos""", (p["id"],))
        p["arts"] = list(dict.fromkeys(r["art"] for r in arts))[:4]
    return out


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

@app.post("/api/transfer/preview")
def transfer_preview(body: dict = Body(...)):
    db.one("SELECT id FROM devices WHERE id = ?", (body.get("to"),)) or _404()
    return ops.transfer_preview(body["to"], body.get("albums") or [], body.get("tracks") or [], body.get("playlists") or [])


@app.post("/api/transfer")
def transfer(body: dict = Body(...)):
    src, dst = body.get("from"), body.get("to")
    if not src or not dst or src == dst:
        raise HTTPException(400, "from/to")
    ops.mountpoint(src)
    ops.mountpoint(dst)
    return ops.submit_transfer(src, dst, body.get("albums") or [], body.get("tracks") or [], body.get("playlists") or [],
                               bool(body.get("convert")))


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
def tray_list(device: str = ""):
    """`plan` per album: what its files will be written as on that DAP."""
    out = tray.listing()
    dev = db.one("SELECT * FROM devices WHERE id = ?", (device,)) if device else None
    if dev:
        for a in out:
            a["plan"] = tray.plan(tray.get(a["id"]), dev)
    artists = {}
    for r in db.q("SELECT album_id, artist FROM stage_tracks ORDER BY disc, track"):
        artists.setdefault(r["album_id"], []).append(r["artist"])
    return [_with_label(a, artists.get(a["id"], [])) for a in out]


@app.get("/api/tray/{aid}")
def tray_get(aid: str):
    a = tray.get(aid) or _404()
    return _with_label(a, [t["artist"] for t in a["tracks"]])


@app.patch("/api/tray/{aid}")
def tray_patch(aid: str, body: dict = Body(...)):
    tray.patch_album(aid, body)
    return tray_get(aid)


@app.delete("/api/tray/{aid}")
def tray_delete(aid: str):
    tray.delete_album(aid)
    return {"ok": True}


@app.patch("/api/tray/tracks/{tid}")
def tray_patch_track(tid: str, body: dict = Body(...)):
    t = db.one("SELECT album_id FROM stage_tracks WHERE id = ?", (tid,)) or _404()
    tray.patch_track(tid, body)
    return tray_get(t["album_id"])


@app.delete("/api/tray/tracks/{tid}")
def tray_delete_track(tid: str):
    t = db.one("SELECT album_id FROM stage_tracks WHERE id = ?", (tid,)) or _404()
    tray.delete_track(tid)
    return tray_get(t["album_id"]) if tray.get(t["album_id"]) else {"deleted": True}


@app.put("/api/tray/{aid}/art")
def tray_art(aid: str, file: UploadFile | None = File(None), url: str | None = Form(None)):
    try:
        tray.set_art(aid, _image(file, url))
    except HTTPException:
        raise
    except Exception as e:
        raise HTTPException(400, f"unreadable image: {e}")
    return tray_get(aid)


@app.delete("/api/tray/{aid}/art")
def tray_art_delete(aid: str):
    tray.set_art(aid, None)
    return tray_get(aid)


@app.put("/api/tray/tracks/{tid}/art")
def tray_track_art(tid: str, file: UploadFile | None = File(None), url: str | None = Form(None)):
    t = db.one("SELECT album_id FROM stage_tracks WHERE id = ?", (tid,)) or _404()
    tray.set_track_art(tid, _image(file, url))
    return tray_get(t["album_id"])


@app.delete("/api/tray/tracks/{tid}/art")
def tray_track_art_delete(tid: str):
    t = db.one("SELECT album_id FROM stage_tracks WHERE id = ?", (tid,)) or _404()
    tray.set_track_art(tid, None)
    return tray_get(t["album_id"])


@app.post("/api/tray/{aid}/commit")
def tray_commit(aid: str, device: str = Body(..., embed=True)):
    ops.mountpoint(device)
    return tray.commit(aid, device)


@app.delete("/api/jobs/{job_id}")
def dismiss_job(job_id: str):
    jobs.dismiss(job_id)
    return {"ok": True}


# ------------------------------------------------------------------ backups

@app.get("/api/backups")
def backups_list():
    return backup.listing()


@app.post("/api/backups")
def backups_create(body: dict = Body(default={})):
    """Starts a background job (with music it can take minutes); the list updates when it is done."""
    opt = lambda k: None if body.get(k) is None else bool(body[k])
    try:
        return backup.submit_create(include_art=opt("art"), include_music=opt("music"))
    except backup.BackupError as e:
        raise HTTPException(409, str(e))


@app.get("/api/backups/{name}")
def backups_download(name: str):
    try:
        p = backup.file(name)
    except FileNotFoundError:
        _404()
    return FileResponse(p, media_type="application/zstd", filename=name)


@app.delete("/api/backups/{name}")
def backups_delete(name: str):
    try:
        backup.delete(name)
    except FileNotFoundError:
        _404()
    return {"ok": True}


@app.post("/api/backups/{name}/restore")
def backups_restore(name: str):
    try:
        return backup.restore(name)
    except FileNotFoundError:
        _404()
    except backup.BackupError as e:
        raise HTTPException(409, str(e))


@app.post("/api/backups/{name}/write-back")
def backups_write_back(name: str, body: dict = Body(...)):
    """Copy one DAP's music from the backup onto a mounted DAP (only what it does not have)."""
    try:
        ops.mountpoint(body.get("to", ""))
        return backup.submit_write_back(name, body.get("from", ""), body.get("to", ""))
    except FileNotFoundError:
        _404()


@app.post("/api/backups/upload")
def backups_upload(file: UploadFile = File(...)):
    try:
        return backup.info(backup.file(backup.save_upload(file.file, file.filename or "")))
    except backup.BackupError as e:
        raise HTTPException(400, str(e))


# ------------------------------------------------------------------ CD

@app.post("/api/cd/rip")
def cd_rip(body: dict = Body(...)):
    if jobs.active("cd"):
        raise HTTPException(409, "busy")
    return cd.rip(body.get("meta") or {})


@app.post("/api/cd/close")
def cd_close():
    try:
        cd.close_tray()
    except OSError as e:
        raise HTTPException(500, str(e))
    return {"ok": True}


@app.post("/api/cd/eject")
def cd_eject():
    # During a rip, the disc comes out when it ends (like the drive's button).
    if jobs.active("cd"):
        return {"ok": True, "later": cd.set_eject_after(True)}
    try:
        cd.eject()
    except OSError as e:
        raise HTTPException(500, str(e))
    return {"ok": True}


@app.post("/api/cd/eject_after")
def cd_eject_after(body: dict = Body(...)):
    """Reserve or cancel the eject at the end of the rip in progress."""
    return {"ok": True, "on": cd.set_eject_after(bool(body.get("on")))}


if (WEB_DIR / "index.html").exists():
    app.mount("/", StaticFiles(directory=WEB_DIR, html=True), name="web")
else:
    @app.get("/")
    def _no_ui():
        return Response("The web UI is not built. Run `npm ci && npm run build` in frontend/ "
                        "(or use the Docker image).\n", media_type="text/plain", status_code=503)
