"""HTTP API and static web UI."""
import logging
import shutil
import tempfile
from pathlib import Path

from fastapi import Body, FastAPI, File, Form, HTTPException, UploadFile
from fastapi.responses import FileResponse, Response
from fastapi.staticfiles import StaticFiles

from . import cd, db, devices, jobs, library, online, transfer
from .config import DATA_DIR, WEB_DIR

logging.basicConfig(level=logging.INFO, format="%(asctime)s %(name)s %(levelname)s %(message)s")

app = FastAPI(title="DapDock")
db.init()


@app.on_event("startup")
def _startup():
    devices.scan()
    devices.start_monitor()


def _404(what="not found"):
    raise HTTPException(404, what)


# ------------------------------------------------------------------ state

def _revision():
    a = db.one("SELECT COUNT(*) AS n, COALESCE(MAX(updated_at), 0) AS u FROM albums")
    p = db.one("SELECT COUNT(*) AS n, COALESCE(MAX(synced_at), 0) AS u FROM placements")
    t = db.one("SELECT COUNT(*) AS n FROM tracks")
    return f"{a['n']}.{a['u']:.3f}.{p['n']}.{p['u']:.3f}.{t['n']}"


@app.get("/api/state")
def state():
    """Everything that changes on its own; the UI polls this."""
    return {"devices": devices.listing(), "jobs": jobs.listing(),
            "cd": cd.status(), "rev": _revision()}


# ------------------------------------------------------------------ devices

@app.post("/api/devices")
def register_device(key: str = Body(..., embed=True)):
    try:
        return {"id": devices.register(key)}
    except KeyError:
        _404("volume disappeared")


DEVICE_FIELDS = {"nickname", "color", "music_root", "path_template", "automount"}


@app.patch("/api/devices/{device_id}")
def patch_device(device_id: str, body: dict = Body(...)):
    if "automount" in body:
        body["automount"] = 1 if body["automount"] else 0
    if "music_root" in body:
        body["music_root"] = "/".join(p for p in str(body["music_root"]).split("/") if p.strip())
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
    if jobs.active_for(device_id=device_id):
        raise HTTPException(409, "busy")
    try:
        devices.unmount(device_id)
    except KeyError:
        _404("not connected")
    except RuntimeError as e:
        raise HTTPException(500, str(e))
    return {"ok": True}


@app.post("/api/devices/{device_id}/preview")
def preview_paths(device_id: str, body: dict = Body(...)):
    dev = db.one("SELECT * FROM devices WHERE id = ?", (device_id,)) or {}
    dev = {**dev, **{k: v for k, v in body.items() if k in ("music_root", "path_template")}}
    album = db.one("""SELECT a.* FROM albums a WHERE EXISTS
                      (SELECT 1 FROM tracks t WHERE t.album_id = a.id)
                      ORDER BY a.updated_at DESC LIMIT 1""")
    if album:
        tracks = db.q("SELECT * FROM tracks WHERE album_id = ? ORDER BY disc, track LIMIT 2", (album["id"],))
    else:
        album = {"title": "Album", "albumartist": "Artist", "year": "2024", "genre": ""}
        tracks = [{"id": "x", "disc": 1, "track": 1, "title": "Title", "artist": "", "ext": "flac"}]
    return {"paths": list(library.render_paths(dev, album, tracks).values())}


# ------------------------------------------------------------------ albums

def _placements(album, rows, busy):
    out = []
    for p in rows:
        state = "synced" if p["synced_at"] >= album["updated_at"] - 0.001 else "stale"
        out.append({"device_id": p["device_id"], "state": state})
    for j in busy:
        if not any(o["device_id"] == j["device_id"] for o in out) and j["kind"] == "transfer":
            out.append({"device_id": j["device_id"], "state": "busy"})
        for o in out:
            if o["device_id"] == j["device_id"]:
                o["state"] = "busy"
    return out


@app.get("/api/albums")
def list_albums():
    albums = db.q("""SELECT a.*, COUNT(t.id) AS track_count, COALESCE(SUM(t.duration), 0) AS duration
                     FROM albums a LEFT JOIN tracks t ON t.album_id = a.id
                     GROUP BY a.id ORDER BY a.albumartist COLLATE NOCASE, a.year, a.title COLLATE NOCASE""")
    place = db.q("SELECT * FROM placements")
    active = jobs.active_for()
    for a in albums:
        a["placements"] = _placements(a, [p for p in place if p["album_id"] == a["id"]],
                                      [j for j in active if j.get("album_id") == a["id"] and j.get("device_id")])
    return albums


@app.get("/api/albums/{album_id}")
def get_album(album_id: str):
    a = db.one("SELECT * FROM albums WHERE id = ?", (album_id,)) or _404()
    a["tracks"] = db.q("SELECT * FROM tracks WHERE album_id = ? ORDER BY disc, track, rowid", (album_id,))
    active = [j for j in jobs.active_for(album_id=album_id) if j.get("device_id")]
    a["placements"] = _placements(a, db.q("SELECT * FROM placements WHERE album_id = ?", (album_id,)), active)
    return a


ALBUM_FIELDS = {"title", "albumartist", "year", "genre"}
TRACK_FIELDS = {"title", "artist", "disc", "track"}


@app.patch("/api/albums/{album_id}")
def patch_album(album_id: str, body: dict = Body(...)):
    body = {k: str(v).strip() for k, v in body.items() if k in ALBUM_FIELDS}
    if db.update("albums", album_id, {**body, "updated_at": db.now()}, ALBUM_FIELDS | {"updated_at"}):
        library.write_album_tags(album_id)
    return get_album(album_id)


@app.delete("/api/albums/{album_id}")
def delete_album(album_id: str):
    library.delete_album(album_id)
    db.x("DELETE FROM placed_files WHERE album_id = ?", (album_id,))
    return {"ok": True}


@app.patch("/api/tracks/{track_id}")
def patch_track(track_id: str, body: dict = Body(...)):
    t = db.one("SELECT * FROM tracks WHERE id = ?", (track_id,)) or _404()
    clean = {}
    for k, v in body.items():
        if k in ("disc", "track"):
            try:
                clean[k] = max(0 if k == "track" else 1, int(v))
            except (TypeError, ValueError):
                continue
        elif k in TRACK_FIELDS:
            clean[k] = str(v).strip()
    db.update("tracks", track_id, clean, TRACK_FIELDS)
    db.x("UPDATE albums SET updated_at = ? WHERE id = ?", (db.now(), t["album_id"]))
    library.write_album_tags(t["album_id"])
    return get_album(t["album_id"])


@app.delete("/api/tracks/{track_id}")
def delete_track(track_id: str):
    t = db.one("SELECT album_id FROM tracks WHERE id = ?", (track_id,)) or _404()
    library.delete_track(track_id)
    return get_album(t["album_id"])


# ------------------------------------------------------------------ artwork

_CACHE = {"Cache-Control": "public, max-age=31536000, immutable"}


@app.get("/api/albums/{album_id}/art/{kind}")
def album_art(album_id: str, kind: str):
    name = {"thumb": "thumb.jpg", "cover": "cover.jpg"}.get(kind) or _404()
    p = library.album_dir(album_id) / name
    return FileResponse(p, headers=_CACHE) if p.exists() else Response(status_code=404)


@app.get("/api/tracks/{track_id}/art")
def track_art(track_id: str):
    t = db.one("SELECT * FROM tracks WHERE id = ?", (track_id,)) or _404()
    p = library.track_art_path(t)
    return FileResponse(p, headers=_CACHE) if p.exists() else Response(status_code=404)


def _image_bytes(file: UploadFile | None, url: str | None) -> bytes:
    if file is not None:
        return file.file.read()
    if url:
        try:
            return online.fetch_image(url)
        except Exception as e:
            raise HTTPException(400, str(e))
    raise HTTPException(400, "no image")


@app.put("/api/albums/{album_id}/art")
def put_album_art(album_id: str, file: UploadFile | None = File(None), url: str | None = Form(None)):
    db.one("SELECT id FROM albums WHERE id = ?", (album_id,)) or _404()
    try:
        library.set_art(album_id, _image_bytes(file, url))
    except HTTPException:
        raise
    except Exception as e:
        raise HTTPException(400, f"unreadable image: {e}")
    return get_album(album_id)


@app.delete("/api/albums/{album_id}/art")
def delete_album_art(album_id: str):
    library.clear_art(album_id)
    return get_album(album_id)


@app.put("/api/tracks/{track_id}/art")
def put_track_art(track_id: str, file: UploadFile | None = File(None), url: str | None = Form(None)):
    t = db.one("SELECT album_id FROM tracks WHERE id = ?", (track_id,)) or _404()
    try:
        library.set_track_art(track_id, _image_bytes(file, url))
    except HTTPException:
        raise
    except Exception as e:
        raise HTTPException(400, f"unreadable image: {e}")
    return get_album(t["album_id"])


@app.delete("/api/tracks/{track_id}/art")
def delete_track_art(track_id: str):
    t = db.one("SELECT album_id FROM tracks WHERE id = ?", (track_id,)) or _404()
    library.set_track_art(track_id, None)
    return get_album(t["album_id"])


@app.get("/api/art/search")
def art_search(artist: str = "", album: str = ""):
    return online.search_art(artist, album)


# ------------------------------------------------------------------ upload

@app.post("/api/upload")
def upload(files: list[UploadFile] = File(...), paths: list[str] = Form(default=[])):
    tmp = Path(tempfile.mkdtemp(prefix="up-", dir=DATA_DIR))
    try:
        items = []
        for i, f in enumerate(files):
            rel = (paths[i] if i < len(paths) and paths[i] else f.filename or f"file{i}").lstrip("/")
            dst = tmp / f"{i:05}{Path(rel).suffix.lower()}"
            with open(dst, "wb") as o:
                shutil.copyfileobj(f.file, o, 1 << 20)
            items.append((rel, dst))
        return {"albums": library.ingest(items)}
    finally:
        shutil.rmtree(tmp, ignore_errors=True)


# ------------------------------------------------------------------ transfer

@app.post("/api/albums/{album_id}/devices/{device_id}")
def place(album_id: str, device_id: str):
    if not devices.mountpoint(device_id):
        raise HTTPException(409, "not mounted")
    return transfer.transfer(album_id, device_id)


@app.delete("/api/albums/{album_id}/devices/{device_id}")
def unplace(album_id: str, device_id: str):
    if not devices.mountpoint(device_id):
        raise HTTPException(409, "not mounted")
    return transfer.remove(album_id, device_id)


@app.delete("/api/jobs/{job_id}")
def dismiss_job(job_id: str):
    jobs.dismiss(job_id)
    return {"ok": True}


# ------------------------------------------------------------------ CD

@app.post("/api/cd/rip")
def cd_rip(body: dict = Body(...)):
    if any(j["lane"] == "cd" for j in jobs.active_for()):
        raise HTTPException(409, "busy")
    return cd.rip(body.get("meta") or {}, body.get("devices") or [], bool(body.get("eject", True)))


@app.post("/api/cd/eject")
def cd_eject():
    if any(j["lane"] == "cd" for j in jobs.active_for()):
        raise HTTPException(409, "busy")
    try:
        cd.eject()
    except OSError as e:
        raise HTTPException(500, str(e))
    return {"ok": True}


# ------------------------------------------------------------------ web

app.mount("/", StaticFiles(directory=WEB_DIR, html=True), name="web")
