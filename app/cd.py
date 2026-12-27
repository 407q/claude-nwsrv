"""Audio CD: drive status and TOC through Linux ioctls, MusicBrainz disc ID,
lookup, and ripping (cdparanoia -> ffmpeg -> FLAC 2ch / 44.1 kHz / 16 bit)."""
import base64
import ctypes
import errno
import fcntl
import hashlib
import logging
import os
import shutil
import struct
import subprocess
import tempfile
import threading
import time
from pathlib import Path

from . import art, hub, jobs, loudness, online, settings, tags, tray, uevent
from .config import CD_DEVICE, DATA_DIR

CDROMREADTOCHDR = 0x5305
CDROMREADTOCENTRY = 0x5306
CDROMEJECT = 0x5309
CDROMCLOSETRAY = 0x5319
CDROM_MEDIA_CHANGED = 0x5325
CDROM_DRIVE_STATUS = 0x5326
CDROM_LOCKDOOR = 0x5329
CDSL_CURRENT = 0x7FFFFFFF
SG_IO = 0x2285
CDS_TRAY_OPEN, CDS_DRIVE_NOT_READY, CDS_DISC_OK = 2, 3, 4
CDROM_LBA = 0x01
LEADOUT = 0xAA
SECTOR_BYTES = 2352

log = logging.getLogger("dapdock.cd")

# What the watcher last saw: {"drive", "state", and the disc's info}. Pages
# read this; only the watcher thread touches the drive for status.
#   state: none | open | empty | loading | disc | unreadable
_seen: dict = {"drive": False, "state": "none"}
_seen_lock = threading.Lock()
# Every open of the drive goes through this lock: the kernel refuses
# CDROMEJECT with EBUSY while a second descriptor is open.
_dev_lock = threading.RLock()
_wake = threading.Event()
# The drive is asked every POLL seconds whatever else happens: the kernel
# sends a uevent when a disc comes or goes, but not when an empty tray is
# opened or closed. Each ask (an open of the device) also makes the kernel
# check for drive events, so a press of the drive's button while the tray
# is locked arrives as a DISK_EJECT_REQUEST uevent within that time.
POLL = 2.0
SETTLE = 20.0   # after a change, a disc that will not read yet is "loading"
# The drive's button (or the eject button) was pressed during a rip: eject
# when it ends, whatever the setting says.
_eject_after = False


def _open():
    return os.open(CD_DEVICE, os.O_RDONLY | os.O_NONBLOCK)


def drive_present() -> bool:
    return bool(CD_DEVICE) and os.path.exists(CD_DEVICE)


def _poll(media_changed=False) -> tuple[str, bool]:
    """Ask the drive itself, once: (state, whether the disc changed since the
    last ask). state: 'none' (no drive) | 'open' | 'empty' | 'notready'
    (spinning up, or a drive that cannot tell) | 'disc'.

    The kernel keeps a "changed since the last CDROM_MEDIA_CHANGED" flag of
    its own for ioctl callers, so a disc swapped between two asks is still
    noticed. Only the watcher asks for it, or the flag would be consumed."""
    if not drive_present():
        return "none", False
    with _dev_lock:
        try:
            fd = _open()
        except OSError:
            return "none", False
        try:
            try:
                s = fcntl.ioctl(fd, CDROM_DRIVE_STATUS, CDSL_CURRENT)
            except OSError:
                s = 0
            changed = False
            if media_changed:
                try:
                    changed = fcntl.ioctl(fd, CDROM_MEDIA_CHANGED, CDSL_CURRENT) == 1
                except OSError:
                    pass
        finally:
            os.close(fd)
    st = {CDS_DISC_OK: "disc", CDS_TRAY_OPEN: "open", CDS_DRIVE_NOT_READY: "notready"}.get(s, "empty")
    return st, changed


def drive_status() -> str:
    """'none' | 'open' | 'empty' | 'notready' | 'disc'."""
    return _poll()[0]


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
    with _seen_lock:
        out = dict(_seen)
    busy = bool(jobs.active("cd"))
    return {**out, "busy": busy, "eject_after": busy and _eject_after}


def set_eject_after(on: bool) -> bool:
    """Reserve (or cancel) an eject for when the rip in progress ends.
    Only while one runs: a reservation must never outlive its rip."""
    global _eject_after
    on = bool(on) and bool(jobs.active("cd"))
    if on != _eject_after:
        _eject_after = on
        hub.poke()
    return on


def _take_eject_after() -> bool:
    global _eject_after
    was, _eject_after = _eject_after, False
    return was


def _publish(seen: dict):
    global _seen
    with _seen_lock:
        changed = seen != _seen
        _seen = seen
    if changed:
        hub.poke()


def _interpret(prev: dict, st: str, changed: bool, settling: bool) -> dict:
    """Turn one answer from the drive into what pages see. The TOC is read
    only when a disc has just appeared or was swapped (or, while settling,
    after a failed read), never while the same disc simply sits there."""
    if st == "notready":
        # Spinning up after the tray closed. A drive that never says more
        # than "not ready" reads as empty once things have settled.
        st = "loading" if settling else "empty"
    base = {"drive": st != "none", "state": st}
    if st != "disc":
        return base
    if jobs.active("cd"):
        return prev if prev.get("discid") else base   # the rip owns the drive
    if changed:
        prev = {}   # another disc, or the same one put back: read it again
    if prev.get("discid") or (prev.get("reason") and not settling):
        return prev
    try:
        toc = read_toc()
        did, toc_str, tracks = disc_id(toc)
    except RuntimeError as e:
        # The TOC was read, but nothing on it is audio (data CD, DVD, …).
        return {**base, "state": "unreadable", "reason": "data", "detail": str(e)}
    except OSError as e:
        if settling:
            # A disc that was just put in often fails to read while it spins up.
            return {**base, "state": "loading"}
        name = errno.errorcode.get(e.errno or 0, "")
        return {**base, "state": "unreadable", "reason": "io", "detail": f"{name} {e.strerror or e}".strip()}
    info = {**base, "discid": did, "tracks": tracks, "releases": None}

    def lookup():
        # The UI shows the TOC meanwhile.
        rel = online.lookup_disc(did, toc_str, len(tracks))
        with _seen_lock:
            same = _seen.get("discid") == did
        if same:
            _publish({**info, "releases": rel})

    threading.Thread(target=lookup, daemon=True).start()
    return info


def nudge():
    """Something happened to the drive (eject, close, rip finished)."""
    _wake.set()


def _on_eject_request():
    """The drive's button was pressed while the tray was locked."""
    if jobs.active("cd"):
        log.info("eject button pressed during a rip: ejecting when it ends")
        set_eject_after(True)
        return

    def go():
        try:
            eject()
        except OSError as e:
            log.warning("eject on button press: %s", e)

    threading.Thread(target=go, daemon=True, name="cd-eject").start()


def start_watcher():
    if not CD_DEVICE:
        return
    name = os.path.basename(os.path.realpath(CD_DEVICE))

    def on_uevent(ev):
        if ev.get("DISK_EJECT_REQUEST") == "1":
            _on_eject_request()
        nudge()

    uevent.subscribe(lambda ev: ev.get("SUBSYSTEM") == "block"
                     and os.path.basename(ev.get("DEVNAME", "")) == name, on_uevent)

    def loop():
        settle_until = 0.0
        last = None
        while True:
            with _seen_lock:
                prev = dict(_seen)
            try:
                st, changed = _poll(media_changed=True)
                if st != last or changed:
                    settle_until = time.monotonic() + SETTLE
                last = st
                cur = _interpret(prev, st, changed, time.monotonic() < settle_until)
            except Exception:
                log.exception("cd check failed")
                cur = prev
            _publish(cur)
            if _wake.wait(POLL):
                _wake.clear()
                settle_until = time.monotonic() + SETTLE

    threading.Thread(target=loop, daemon=True, name="cd-watch").start()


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


class ScsiError(OSError):
    """A SCSI command the drive answered with CHECK CONDITION (or that never
    got through). key/asc/ascq are the sense data, for the logs."""

    def __init__(self, cdb: bytes, msg: str, key=-1, asc=-1, ascq=-1):
        super().__init__(errno.EIO, f"SCSI {cdb[0]:#04x}: {msg}")
        self.key, self.asc, self.ascq = key, asc, ascq


def _sense(sb: bytes) -> tuple[int, int, int]:
    if len(sb) >= 14 and sb[0] & 0x7F in (0x70, 0x71):   # fixed format
        return sb[2] & 0x0F, sb[12], sb[13]
    if len(sb) >= 4 and sb[0] & 0x7F in (0x72, 0x73):    # descriptor format
        return sb[1] & 0x0F, sb[2], sb[3]
    return -1, -1, -1


def _scsi(fd, cdb: bytes, tries: int = 3):
    """Send one no-data SCSI command through SG_IO (sr supports it).

    A drive reports a pending UNIT ATTENTION (after a rip, a media change or a
    reset) on the next command it gets, and "becoming ready" while it spins
    up; both clear by themselves, so those are tried again."""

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
    for attempt in range(tries):
        sense = ctypes.create_string_buffer(32)
        h = SgIoHdr(interface_id=ord("S"), dxfer_direction=-1,  # SG_DXFER_NONE
                    cmd_len=len(cdb), mx_sb_len=len(sense),
                    cmdp=ctypes.addressof(cmd), sbp=ctypes.addressof(sense), timeout=20000)
        fcntl.ioctl(fd, SG_IO, h)
        if h.status == 0 and h.host_status == 0:
            return
        key, asc, ascq = _sense(sense.raw[:h.sb_len_wr])
        err = ScsiError(cdb, f"status {h.status:#x}, host {h.host_status}, driver {h.driver_status}, "
                             f"sense {key:x}/{asc:02x}/{ascq:02x}", key, asc, ascq)
        if attempt + 1 < tries and (key == 0x6 or (key == 0x2 and asc == 0x04 and ascq == 0x01)):
            time.sleep(0.5)
            continue
        raise err


ALLOW_REMOVAL = bytes([0x1E, 0, 0, 0, 0, 0])   # PREVENT ALLOW MEDIUM REMOVAL, prevent = 0
START_UNIT = bytes([0x1B, 0, 0, 0, 0x01, 0])   # START STOP UNIT: start
EJECT_UNIT = bytes([0x1B, 0, 0, 0, 0x02, 0])   # START STOP UNIT: stop + eject (LoEj)


def _lockdoor(fd, lock: bool):
    """The kernel's own tray lock. Locked this way it stays locked across
    opens and closes (other processes, the watcher), and the drive's button
    then only reports an eject request; unlocked, the kernel unlocks the
    tray whenever the last descriptor closes."""
    fcntl.ioctl(fd, CDROM_LOCKDOOR, 1 if lock else 0)


def lock():
    if not drive_present():
        return
    with _dev_lock:
        fd = _open()
        try:
            _lockdoor(fd, True)
        finally:
            os.close(fd)


def unlock():
    """Release the tray lock so the drive's own button works again: the
    kernel's (which udev's cdrom_id may also have set) and the drive's."""
    if not drive_present():
        return
    with _dev_lock:
        fd = _open()
        try:
            try:
                _lockdoor(fd, False)
            except OSError:
                pass
            _scsi(fd, ALLOW_REMOVAL)
        finally:
            os.close(fd)


def _gone(timeout: float = 5.0) -> bool:
    """Wait until the drive no longer reports a loaded disc."""
    end = time.monotonic() + timeout
    while True:
        if drive_status() != "disc":
            return True
        if time.monotonic() >= end:
            return False
        time.sleep(0.4)


def eject():
    """Open the tray, and check that it did.

    1. Clear the kernel's tray lock (CDROMEJECT is refused with EBUSY while
       it is set, and udev's cdrom_id sets it) and ask with CDROMEJECT.
    2. If that is refused (EBUSY also while another descriptor is open),
       send the SCSI commands util-linux eject sends: ALLOW MEDIUM REMOVAL,
       START, then STOP + eject.
    3. Last, run util-linux eject itself, when it is installed.
    Every step that failed is logged and named in the error."""
    if not drive_present():
        return
    errs = []
    with _dev_lock:
        fd = _open()
        try:
            try:
                _lockdoor(fd, False)
            except OSError as e:
                errs.append(f"unlock: {e.strerror or e}")
            try:
                fcntl.ioctl(fd, CDROMEJECT, 0)
            except OSError as e:
                errs.append(f"CDROMEJECT: {e.strerror or e}")
                try:
                    _scsi(fd, ALLOW_REMOVAL)
                    try:
                        _scsi(fd, START_UNIT)
                    except OSError as e2:   # e.g. no medium: eject anyway
                        log.debug("eject: start unit: %s", e2)
                    _scsi(fd, EJECT_UNIT)
                except OSError as e2:
                    errs.append(str(e2))
        finally:
            os.close(fd)
    nudge()
    if _gone():
        if errs:
            log.info("ejected after: %s", "; ".join(errs))
        return
    errs.append("the drive still reports a disc")
    tool = shutil.which("eject")
    if tool:
        try:
            r = subprocess.run([tool, CD_DEVICE], capture_output=True, text=True, timeout=30)
            if r.returncode == 0 and _gone():
                log.warning("ejected only by util-linux eject; before it: %s", "; ".join(errs))
                nudge()
                return
            errs.append(f"eject(1): exit {r.returncode} {r.stderr.strip()}".strip())
        except (OSError, subprocess.SubprocessError) as e:
            errs.append(f"eject(1): {e}")
    errs.append("open by: " + (", ".join(_holders()) or "none found"))
    msg = "eject failed: " + "; ".join(errs)
    log.warning(msg)
    raise OSError(errno.EIO, msg)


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
    # Locked, the drive's button cannot pull the disc out from under
    # cdparanoia; a press arrives as an eject request instead and reserves
    # an eject for the end (see _on_eject_request).
    try:
        lock()
    except OSError as e:
        log.warning("could not lock the tray for the rip: %s", e)
    ok = False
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
        ok = True
    finally:
        shutil.rmtree(work, ignore_errors=True)
        # Released even when the rip failed: a tray left locked is the one
        # thing the user cannot undo from the drive.
        reserved = _take_eject_after()
        try:
            if reserved or (ok and cfg["cd_eject"]):
                eject()
            else:
                unlock()
        except OSError as e:
            log.warning("after rip: %s", e)
        hub.poke()
        nudge()
    loudness.submit_stage([aid])
    return {"stage_id": aid}


def rip(meta: dict):
    _take_eject_after()   # a reservation belongs to one rip only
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
    nudge()
