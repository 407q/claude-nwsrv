"""Audio CD: drive status and TOC through Linux ioctls, MusicBrainz disc ID,
lookup, and ripping (cdparanoia -> ffmpeg -> FLAC 2ch / 44.1 kHz / 16 bit)."""
import base64
import fcntl
import hashlib
import os
import shutil
import struct
import subprocess
import tempfile
import threading
import time
from pathlib import Path

from . import db, devices, jobs, library, online, transfer
from .config import CD_DEVICE, DATA_DIR

CDROMREADTOCHDR = 0x5305
CDROMREADTOCENTRY = 0x5306
CDROMEJECT = 0x5309
CDROM_DRIVE_STATUS = 0x5326
CDS_TRAY_OPEN, CDS_DISC_OK = 2, 4
CDROM_LBA = 0x01
LEADOUT = 0xAA
SECTOR_BYTES = 2352

_cache: dict = {"discid": None, "info": None}
_cache_lock = threading.Lock()


def _open():
    return os.open(CD_DEVICE, os.O_RDONLY | os.O_NONBLOCK)


def drive_present() -> bool:
    return bool(CD_DEVICE) and os.path.exists(CD_DEVICE)


def drive_status() -> str:
    """'none' (no drive) | 'open' | 'empty' | 'disc'."""
    if not drive_present():
        return "none"
    try:
        fd = _open()
    except OSError:
        return "none"
    try:
        s = fcntl.ioctl(fd, CDROM_DRIVE_STATUS, 0x7FFFFFFF)
    except OSError:
        s = 0
    finally:
        os.close(fd)
    return {CDS_DISC_OK: "disc", CDS_TRAY_OPEN: "open"}.get(s, "empty")


def read_toc() -> list[dict]:
    """[{num, lba, data}] including the lead-out as num 0xAA."""
    fd = _open()
    try:
        hdr = bytearray(2)
        fcntl.ioctl(fd, CDROMREADTOCHDR, hdr, True)
        first, last = hdr[0], hdr[1]
        out = []
        for n in list(range(first, last + 1)) + [LEADOUT]:
            buf = bytearray(struct.pack("=BBBxiB3x", n, 0, CDROM_LBA, 0, 0))
            fcntl.ioctl(fd, CDROMREADTOCENTRY, buf, True)
            _, adr_ctrl, _, lba, _ = struct.unpack("=BBBxiB3x", bytes(buf))
            out.append({"num": n, "lba": lba, "data": bool((adr_ctrl >> 4) & 0x04)})
        return out
    finally:
        os.close(fd)


def disc_id(toc: list[dict]):
    """MusicBrainz disc ID and TOC string, computed like libdiscid does."""
    tracks = [t for t in toc if t["num"] != LEADOUT]
    leadout = next(t for t in toc if t["num"] == LEADOUT)["lba"]
    audio = [t for t in tracks if not t["data"]]
    if not audio:
        raise RuntimeError("no audio tracks")
    first, last = audio[0]["num"], audio[-1]["num"]
    # Enhanced CD: a data session follows the audio; the audio lead-out
    # sits 11400 sectors before the data track.
    trailing_data = [t for t in tracks if t["data"] and t["num"] > last]
    if trailing_data:
        leadout = trailing_data[0]["lba"] - 11400
    offsets = {t["num"]: t["lba"] + 150 for t in audio}
    s = f"{first:02X}{last:02X}{leadout + 150:08X}" + "".join(
        f"{offsets.get(i, 0):08X}" for i in range(1, 100))
    digest = base64.b64encode(hashlib.sha1(s.encode()).digest()).decode()
    did = digest.translate(str.maketrans("+/=", "._-"))
    toc_str = " ".join(str(v) for v in [first, last, leadout + 150, *[offsets[t["num"]] for t in audio]])
    ends = [t["lba"] for t in audio[1:]] + [leadout]
    lengths = [(e - t["lba"]) / 75 for t, e in zip(audio, ends)]
    return did, toc_str, [{"num": t["num"], "sectors": e - t["lba"], "duration": d}
                          for t, e, d in zip(audio, ends, lengths)]


def status() -> dict:
    st = drive_status()
    out = {"drive": st != "none", "state": st,
           "busy": any(j["lane"] == "cd" for j in jobs.active_for())}
    if st != "disc":
        with _cache_lock:
            _cache.update(discid=None, info=None)
        return out
    with _cache_lock:
        if _cache["info"] and out["busy"]:
            return {**out, **_cache["info"]}
    try:
        toc = read_toc()
        did, toc_str, tracks = disc_id(toc)
    except Exception as e:
        return {**out, "state": "unreadable", "error": str(e)}
    with _cache_lock:
        if _cache["discid"] == did and _cache["info"]:
            return {**out, **_cache["info"]}
        # Look the disc up in the background; the UI shows the TOC meanwhile.
        info = {"discid": did, "tracks": tracks, "releases": None}
        _cache.update(discid=did, info=info)

    def lookup():
        rel = online.lookup_disc(did, toc_str, len(tracks))
        with _cache_lock:
            if _cache["discid"] == did:
                _cache["info"] = {**info, "releases": rel}

    threading.Thread(target=lookup, daemon=True).start()
    return {**out, **info}


def eject():
    if not drive_present():
        return
    fd = _open()
    try:
        fcntl.ioctl(fd, CDROMEJECT, 0)
    finally:
        os.close(fd)


def _rip_track(num: int, sectors: int, wav: Path, on_frac):
    expected = sectors * SECTOR_BYTES + 44
    p = subprocess.Popen(["cdparanoia", "-q", "-d", CD_DEVICE, "-w", str(num), str(wav)],
                         stdout=subprocess.DEVNULL, stderr=subprocess.PIPE)
    while p.poll() is None:
        time.sleep(0.5)
        try:
            on_frac(min(0.99, wav.stat().st_size / expected))
        except OSError:
            pass
    if p.returncode != 0 or not wav.exists():
        raise RuntimeError((p.stderr.read() or b"").decode(errors="replace").strip()[-300:]
                           or f"cdparanoia failed on track {num}")


def _encode(wav: Path, flac: Path):
    r = subprocess.run(["ffmpeg", "-nostdin", "-v", "error", "-y", "-i", str(wav),
                        "-map_metadata", "-1", "-c:a", "flac", "-compression_level", "8",
                        "-ar", "44100", "-ac", "2", "-sample_fmt", "s16", str(flac)],
                       capture_output=True, text=True)
    if r.returncode != 0:
        raise RuntimeError(r.stderr.strip()[-300:] or "ffmpeg failed")


def _do_rip(job, meta: dict, device_ids: list[str], eject_after: bool):
    info = status()
    if info.get("state") != "disc" or not info.get("tracks"):
        raise RuntimeError("no audio disc")
    if not shutil.which("cdparanoia"):
        raise RuntimeError("cdparanoia is not installed")
    toc_tracks = info["tracks"]
    disc = int(meta.get("disc") or 1)
    album_id, _ = library.find_or_create_album(
        meta.get("title") or "", meta.get("artist") or "", meta.get("year") or "",
        meta.get("genre") or "", source="cd", mbid=meta.get("release_id") or "")
    job.rec["album_id"] = album_id
    # Re-ripping a disc replaces its earlier tracks.
    for t in db.q("SELECT id FROM tracks WHERE album_id = ? AND disc = ?", (album_id, disc)):
        library.delete_track(t["id"])
    if meta.get("art_url"):
        try:
            library.set_art(album_id, online.fetch_image(meta["art_url"]))
        except Exception:
            pass
    names = meta.get("tracks") or []
    total = sum(t["sectors"] for t in toc_tracks)
    done = 0
    work = Path(tempfile.mkdtemp(prefix="rip-", dir=DATA_DIR))
    try:
        for i, t in enumerate(toc_tracks):
            job.rec["track"] = i
            job.progress(done / total, f"{i + 1}/{len(toc_tracks)}")
            wav, flac = work / f"{t['num']:02}.wav", work / f"{t['num']:02}.flac"
            _rip_track(t["num"], t["sectors"], wav,
                       lambda f, base=done, s=t["sectors"]: job.progress((base + f * s) / total))
            _encode(wav, flac)
            wav.unlink(missing_ok=True)
            nm = names[i] if i < len(names) else {}
            m = library.read_file(flac)
            m.update(title=nm.get("title") or f"Track {t['num']}", artist=nm.get("artist") or "",
                     track=i + 1, disc=disc)
            library.add_track_file(album_id, flac, m)
            done += t["sectors"]
            db.x("UPDATE albums SET updated_at = ? WHERE id = ?", (db.now(), album_id))
    finally:
        shutil.rmtree(work, ignore_errors=True)
    library.write_album_tags(album_id)
    for did in device_ids:
        if devices.mountpoint(did):
            transfer.transfer(album_id, did)
    if eject_after:
        try:
            eject()
        except OSError:
            pass
    return {"album_id": album_id}


def rip(meta: dict, device_ids: list[str], eject_after=True):
    return jobs.submit("cd", "rip", lambda j: _do_rip(j, meta, device_ids, eject_after),
                       title=meta.get("title") or "CD", device_ids=device_ids)
