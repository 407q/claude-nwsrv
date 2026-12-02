"""Audio CD: drive status and TOC through Linux ioctls, MusicBrainz disc ID,
lookup, and ripping (cdparanoia -> ffmpeg -> FLAC 2ch / 44.1 kHz / 16 bit)."""
import base64
import ctypes
import errno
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

from . import art, jobs, online, settings, tags, tray
from .config import CD_DEVICE, DATA_DIR

CDROMREADTOCHDR = 0x5305
CDROMREADTOCENTRY = 0x5306
CDROMEJECT = 0x5309
CDROMCLOSETRAY = 0x5319
CDROM_DRIVE_STATUS = 0x5326
CDROM_LOCKDOOR = 0x5329
SG_IO = 0x2285
CDS_TRAY_OPEN, CDS_DISC_OK = 2, 4
CDROM_LBA = 0x01
LEADOUT = 0xAA
SECTOR_BYTES = 2352

_cache: dict = {"discid": None, "info": None}
_cache_lock = threading.Lock()
# Every open of the drive goes through this lock. The kernel refuses
# CDROMEJECT with EBUSY while a second descriptor is open, and the UI polls
# the drive status every second or so from another worker thread.
_dev_lock = threading.RLock()


def _open():
    return os.open(CD_DEVICE, os.O_RDONLY | os.O_NONBLOCK)


def drive_present() -> bool:
    return bool(CD_DEVICE) and os.path.exists(CD_DEVICE)


def drive_status() -> str:
    """'none' (no drive) | 'open' | 'empty' | 'disc'."""
    if not drive_present():
        return "none"
    with _dev_lock:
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
    with _dev_lock:
        return _read_toc()


def _read_toc() -> list[dict]:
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
        raise RuntimeError(f"{len(tracks)} data track(s), no audio")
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
           "busy": bool(jobs.active("cd"))}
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
    except RuntimeError as e:
        # The TOC was read, but nothing on it is audio (data CD, DVD, …).
        return {**out, "state": "unreadable", "reason": "data", "detail": str(e)}
    except OSError as e:
        name = errno.errorcode.get(e.errno or 0, "")
        return {**out, "state": "unreadable", "reason": "io", "detail": f"{name} {e.strerror or e}".strip()}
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


def _holders() -> list[str]:
    """Processes that have the drive open ("name[pid]"), for error messages."""
    try:
        target = os.stat(CD_DEVICE).st_rdev
    except OSError:
        return []
    out = []
    for pid in filter(str.isdigit, os.listdir("/proc")):
        try:
            fds = os.listdir(f"/proc/{pid}/fd")
        except OSError:
            continue
        for fd in fds:
            try:
                st = os.stat(f"/proc/{pid}/fd/{fd}")
            except OSError:
                continue
            if st.st_rdev == target and (st.st_mode & 0o170000) == 0o060000:
                try:
                    name = Path(f"/proc/{pid}/comm").read_text().strip()
                except OSError:
                    name = "?"
                out.append(f"{name}[{pid}]")
                break
    return out


def _scsi(fd, cdb: bytes):
    """Send one no-data SCSI command through SG_IO (sr supports it)."""

    class SgIoHdr(ctypes.Structure):
        _fields_ = [("interface_id", ctypes.c_int), ("dxfer_direction", ctypes.c_int),
                    ("cmd_len", ctypes.c_ubyte), ("mx_sb_len", ctypes.c_ubyte),
                    ("iovec_count", ctypes.c_ushort), ("dxfer_len", ctypes.c_uint),
                    ("dxferp", ctypes.c_void_p), ("cmdp", ctypes.c_void_p),
                    ("sbp", ctypes.c_void_p), ("timeout", ctypes.c_uint),
                    ("flags", ctypes.c_uint), ("pack_id", ctypes.c_int),
                    ("usr_ptr", ctypes.c_void_p), ("status", ctypes.c_ubyte),
                    ("masked_status", ctypes.c_ubyte), ("msg_status", ctypes.c_ubyte),
                    ("sb_len_wr", ctypes.c_ubyte), ("host_status", ctypes.c_ushort),
                    ("driver_status", ctypes.c_ushort), ("resid", ctypes.c_int),
                    ("duration", ctypes.c_uint), ("info", ctypes.c_uint)]

    cmd = ctypes.create_string_buffer(cdb, len(cdb))
    sense = ctypes.create_string_buffer(32)
    h = SgIoHdr(interface_id=ord("S"), dxfer_direction=-1,  # SG_DXFER_NONE
                cmd_len=len(cdb), mx_sb_len=len(sense),
                cmdp=ctypes.addressof(cmd), sbp=ctypes.addressof(sense), timeout=10000)
    fcntl.ioctl(fd, SG_IO, h)
    if h.status or h.host_status or h.driver_status:
        raise OSError(errno.EIO, f"SCSI {cdb[0]:#04x} failed (status {h.status}, "
                                 f"host {h.host_status}, driver {h.driver_status})")


def unlock():
    """Release the tray lock so the drive's own button works again.

    The kernel keeps the tray locked while anything has the drive open for
    data; this clears a lock that was left behind. Needs CAP_SYS_ADMIN when
    another process still has the drive open."""
    if not drive_present():
        return
    with _dev_lock:
        fd = _open()
        try:
            try:
                fcntl.ioctl(fd, CDROM_LOCKDOOR, 0)
            except OSError:
                pass
            # PREVENT ALLOW MEDIUM REMOVAL, prevent = 0
            _scsi(fd, bytes([0x1E, 0, 0, 0, 0, 0]))
        finally:
            os.close(fd)


def eject():
    """Open the tray. Like util-linux eject: try the cdrom ioctl first, and
    if the kernel refuses (EBUSY when another descriptor is open), unlock
    and send START STOP UNIT (LoEj) directly."""
    if not drive_present():
        return
    with _dev_lock:
        fd = _open()
        try:
            try:
                fcntl.ioctl(fd, CDROMEJECT, 0)
                return
            except OSError as e:
                first = e
            try:
                fcntl.ioctl(fd, CDROM_LOCKDOOR, 0)
            except OSError:
                pass
            try:
                _scsi(fd, bytes([0x1E, 0, 0, 0, 0, 0]))     # allow medium removal
                _scsi(fd, bytes([0x1B, 0, 0, 0, 0x02, 0]))  # START STOP UNIT: eject
            except OSError as e:
                who = ", ".join(_holders()) or "none found"
                raise OSError(first.errno or e.errno,
                              f"eject failed: {first.strerror or first}; SCSI fallback: {e}; "
                              f"open by: {who}") from e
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


def _encode(wav: Path, flac: Path, level: int):
    r = subprocess.run(["ffmpeg", "-nostdin", "-v", "error", "-y", "-i", str(wav),
                        "-map_metadata", "-1", "-c:a", "flac", "-compression_level", str(level),
                        "-ar", "44100", "-ac", "2", "-sample_fmt", "s16", str(flac)],
                       capture_output=True, text=True)
    if r.returncode != 0:
        raise RuntimeError(r.stderr.strip()[-300:] or "ffmpeg failed")


def _do_rip(job, meta: dict):
    """Rip every track into the tray."""
    info = status()
    if info.get("state") != "disc" or not info.get("tracks"):
        raise RuntimeError("no audio disc")
    if not shutil.which("cdparanoia"):
        raise RuntimeError("cdparanoia is not installed")
    cfg = settings.get_all()
    toc_tracks = info["tracks"]
    disc = int(meta.get("disc") or 1)
    art_key = ""
    if meta.get("art_url"):
        try:
            art_key = art.put(online.fetch_image(meta["art_url"]))
        except Exception:
            pass
    aid = tray.create_album(meta.get("title") or "", meta.get("artist") or "", meta.get("year") or "",
                            meta.get("genre") or "", source="cd", art_key=art_key)
    job.rec["stage_id"] = aid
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
            _encode(wav, flac, cfg["flac_level"])
            wav.unlink(missing_ok=True)
            nm = names[i] if i < len(names) else {}
            m = tags.read(flac)
            m.update(title=nm.get("title") or f"Track {t['num']}", artist=nm.get("artist") or "",
                     track=i + 1, disc=disc)
            tray.add_file(aid, flac, m, flac.name)
            done += t["sectors"]
    finally:
        shutil.rmtree(work, ignore_errors=True)
    try:
        if cfg["cd_eject"]:
            eject()
        else:
            unlock()
    except OSError as e:
        print(f"cd: after rip: {e}", flush=True)
    return {"stage_id": aid}


def rip(meta: dict):
    return jobs.submit("cd", "rip", lambda j: _do_rip(j, meta), title=meta.get("title") or "CD")



def close_tray():
    if not drive_present():
        return
    with _dev_lock:
        fd = _open()
        try:
            fcntl.ioctl(fd, CDROMCLOSETRAY, 0)
        finally:
            os.close(fd)
