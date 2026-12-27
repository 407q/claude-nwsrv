"""Detect USB mass-storage volumes, match them to registered DAPs, mount them.

A "volume" is one mountable filesystem on a USB-attached disk. A DAP shows its
internal memory and each microSD slot as volumes of their own, and each is
registered independently (they share maker/model/serial). `unit` says which
volumes sit in the same body, and `lun` which one of them it is: 0 is the
internal memory, then the slots in order. Pulling the cable takes all of a body
away at once, so ejecting and mounting act on all of it.

Identity of a volume = (USB serial, filesystem UUID). The filesystem UUID
alone is usually unique for FAT/exFAT (volume serial), the USB serial guards
against collisions between cards formatted by the same firmware.
"""
import json
import logging
import os
import select
import shutil
import subprocess
import threading
import time
from collections import Counter
from pathlib import Path

from . import db, hub, index, jobs, settings, transcode, uevent
from .config import FAKE_DEVICES, MOUNT_ROOT, SCAN_INTERVAL

log = logging.getLogger("dapdock.devices")

# USB vendor IDs of companies that make (or whose chips are inside) DAPs.
# Used for the maker fallback and for the "probably a DAP" hint.
DAP_VENDORS = {
    "054c": "Sony",
    "2972": "FiiO",
    "4102": "Astell&Kern",
    "0781": "SanDisk",
    "05ac": "Apple",
    "0e8d": "MediaTek",
    "2207": "Rockchip",
    "601a": "Ingenic",
    "1f3a": "Allwinner",
    "32bb": "HiBy",
    "33c3": "Shanling",
    "2fc6": "iBasso",
    "0a12": "Cayin",
    "0bda": "Realtek",
    "04e8": "Samsung",
    "0e79": "Archos",
    "041e": "Creative",
    "0746": "Onkyo",
    "08e4": "Pioneer",
}
DAP_HINTS = ("walkman", "dap", "player", "audio", "music", "fiio", "hiby",
             "shanling", "ibasso", "astell", "cayin", "nw-", "zx", "mp3",
             "pioneer", "xdp-", "onkyo", "dp-s1", "dp-x1")

_lock = threading.RLock()
_volumes: dict[str, dict] = {}      # key -> volume (connected now)
_user_unmounted: set[str] = set()   # keys the user explicitly unmounted
_fake_mounted: set[str] = set()
_listeners = []


def _read(p: Path) -> str:
    try:
        return p.read_text(errors="replace").strip()
    except OSError:
        return ""


def _usb_info(disk_name: str) -> dict:
    """Walk sysfs upwards from the block device to the USB device node."""
    try:
        p = Path(os.path.realpath(f"/sys/block/{disk_name}"))
    except OSError:
        return {}
    while p != p.parent:
        if (p / "idVendor").exists():
            return {
                "unit": p.name,
                "vid": _read(p / "idVendor"),
                "pid": _read(p / "idProduct"),
                "manufacturer": _read(p / "manufacturer"),
                "product": _read(p / "product"),
                "serial": _read(p / "serial"),
            }
        p = p.parent
    return {}


def _maker(usb: dict) -> str:
    """Onkyo and Pioneer players come from one company, which signs both "O&P Innovations"
    under Onkyo's vendor ID. The brand on the body is in the product name."""
    name = _clean(usb.get("manufacturer"))
    if name == "O&P Innovations":
        return "Pioneer" if _clean(usb.get("product")).upper().startswith("XDP") else "Onkyo"
    return name


def _lun(disk_name: str) -> int:
    """The last part of the SCSI address (host:channel:target:lun)."""
    addr = os.path.basename(os.path.realpath(f"/sys/block/{disk_name}/device"))
    n = addr.rpartition(":")[2]
    return int(n) if n.isdigit() else 0


def _mounts() -> dict[str, str]:
    out = {}
    for line in _read(Path("/proc/self/mounts")).splitlines():
        parts = line.split()
        if len(parts) >= 2:
            out[parts[0]] = parts[1].replace("\\040", " ")
    return out


def _lsblk() -> list[dict]:
    try:
        r = subprocess.run(
            ["lsblk", "-J", "-b", "-o",
             "NAME,PATH,TYPE,TRAN,VENDOR,MODEL,SERIAL,SIZE,FSTYPE,UUID,LABEL,RM"],
            capture_output=True, text=True, timeout=10)
        return json.loads(r.stdout or "{}").get("blockdevices", [])
    except Exception as e:  # lsblk missing / no permission
        log.warning("lsblk failed: %s", e)
        return []


def _probe_uuid(dev: str) -> str:
    """Read the UUID from the filesystem itself when lsblk only had udev's (empty) answer."""
    try:
        r = subprocess.run(["blkid", "-p", "-s", "UUID", "-o", "value", dev],
                           capture_output=True, text=True, timeout=10)
        return r.stdout.strip()
    except Exception:
        return ""


def _clean(s):
    return " ".join((s or "").split())


def _real_volumes() -> list[dict]:
    vols = []
    mounts = _mounts()
    found = [(d, _usb_info(d["name"])) for d in _lsblk() if d.get("type") == "disk" and d.get("tran") == "usb"]
    # Empty slots count too: the disk is there, with a size of 0.
    slots = Counter(usb.get("unit") or d["name"] for d, usb in found)
    for disk, usb in found:
        unit = usb.get("unit") or disk["name"]
        vid = usb.get("vid", "")
        vendor = _maker(usb) or _clean(disk.get("vendor")) or DAP_VENDORS.get(vid, "")
        model = _clean(usb.get("product")) or _clean(disk.get("model"))
        serial = usb.get("serial") or _clean(disk.get("serial"))
        # Partitions, or the bare disk when it carries a filesystem directly.
        parts = [c for c in disk.get("children") or [] if c.get("fstype")]
        if not parts and disk.get("fstype"):
            parts = [disk]
        for n, part in enumerate(parts):
            fs_uuid = part.get("uuid") or _probe_uuid(part["path"])
            if not fs_uuid:
                # No filesystem UUID (lsblk had no udev data, or the firmware wrote a
                # zero volume serial). Without a stand-in the volume could be
                # registered but never matched again, and setup would loop.
                fs_uuid = f"nouuid:{n}:{part.get('fstype') or ''}:{int(part.get('size') or 0)}"
            vols.append({
                "key": f"{serial}|{fs_uuid or part['path']}",
                "dev": part["path"],
                "disk": disk["path"], "unit": unit, "lun": _lun(disk["name"]), "slots": slots[unit],
                "fs_uuid": fs_uuid,
                "fstype": part.get("fstype") or "",
                "label": part.get("label") or "",
                "size": int(part.get("size") or 0),
                "usb_serial": serial,
                "usb_id": f"{vid}:{usb.get('pid', '')}" if vid else "",
                "vendor": vendor,
                "model": model,
                "system_mount": mounts.get(part["path"]),
                "likely_dap": vid in DAP_VENDORS or any(
                    h in f"{vendor} {model} {part.get('label') or ''}".lower() for h in DAP_HINTS),
                "fake": False,
            })
    return vols


def _fake_volumes() -> list[dict]:
    vols = []
    for i, path in enumerate(FAKE_DEVICES):
        p = Path(path)
        if not p.is_dir():
            continue
        key = f"fake|{p}"
        meta = {}
        if (p / ".fake-device.json").exists():
            try:
                meta = json.loads((p / ".fake-device.json").read_text())
            except ValueError:
                pass
        vols.append({
            "key": key, "dev": str(p), "disk": str(p), "fs_uuid": f"FAKE-{i:04X}",
            "fstype": "vfat", "label": meta.get("label", p.name.upper()),
            "size": 0, "usb_serial": f"FAKE{i}", "usb_id": "054c:0000",
            "vendor": meta.get("vendor", "Sony"), "model": meta.get("model", f"Simulated {p.name}"),
            "unit": meta.get("unit", key), "lun": meta.get("lun", 0), "slots": meta.get("slots", 1),
            "system_mount": str(p) if key in _fake_mounted else None,
            "likely_dap": True, "fake": True,
        })
    return vols


def _match(vol: dict, rows: list[dict]):
    for r in rows:
        if r["fs_uuid"] and r["fs_uuid"] == vol["fs_uuid"] and (
                not r["usb_serial"] or not vol["usb_serial"] or r["usb_serial"] == vol["usb_serial"]):
            return r
    return None


def mount_dir(device_id: str) -> Path:
    return MOUNT_ROOT / device_id


def _mount(vol: dict, device_id: str):
    if vol["fake"]:
        _fake_mounted.add(vol["key"])
        return
    if vol["system_mount"]:
        return
    target = mount_dir(device_id)
    target.mkdir(parents=True, exist_ok=True)
    opts = {
        "vfat": "utf8,shortname=mixed,flush,noatime",
        "exfat": "iocharset=utf8,noatime",
    }.get(vol["fstype"], "noatime")
    r = subprocess.run(["mount", "-o", opts, vol["dev"], str(target)],
                       capture_output=True, text=True, timeout=30)
    if r.returncode != 0:
        raise RuntimeError(r.stderr.strip() or "mount failed")


def _unmount(vol: dict, lazy=False):
    if vol["fake"]:
        _fake_mounted.discard(vol["key"])
        return
    mp = vol.get("system_mount")
    if not mp:
        return
    subprocess.run(["sync"], timeout=120)
    args = ["umount", "-l", mp] if lazy else ["umount", mp]
    r = subprocess.run(args, capture_output=True, text=True, timeout=60)
    if r.returncode != 0:
        raise RuntimeError(r.stderr.strip() or "umount failed")
    if mp.startswith(str(MOUNT_ROOT)):
        try:
            os.rmdir(mp)
        except OSError:
            pass


def scan():
    """Refresh the connected-volume table; automount registered devices."""
    vols = _real_volumes() + _fake_volumes()
    rows = db.q("SELECT * FROM devices")
    seen = set()
    with _lock:
        for v in vols:
            seen.add(v["key"])
            row = _match(v, rows)
            v["device_id"] = row["id"] if row else None
            if row:
                if v["model"] and (row["vendor"], row["model"]) != (v["vendor"], v["model"]):
                    db.x("UPDATE devices SET vendor = ?, model = ? WHERE id = ?", (v["vendor"], v["model"], row["id"]), quiet=True)
                # Only what changed: scans run on every uevent and mount change.
                if db.now() - (row["last_seen"] or 0) > 60:
                    db.x("UPDATE devices SET last_seen = ? WHERE id = ?", (db.now(), row["id"]), quiet=True)
                if v["system_mount"]:
                    u = _usage(v["system_mount"])
                    if u and (u["total"], u["used"]) != (row["usage_total"], row["usage_used"]):
                        db.x("UPDATE devices SET usage_total = ?, usage_used = ? WHERE id = ?",
                             (u["total"], u["used"], row["id"]), quiet=True)
                if (row["automount"] and not v["system_mount"]
                        and v["key"] not in _user_unmounted):
                    try:
                        _mount(v, row["id"])
                        v["system_mount"] = str(v["dev"]) if v["fake"] else str(mount_dir(row["id"]))
                        request_scan(row["id"], Path(v["system_mount"]))
                    except Exception as e:
                        log.warning("automount %s failed: %s", v["dev"], e)
                        _user_unmounted.add(v["key"])  # do not retry in a loop
        # Volumes yanked without unmounting: clean the stale mount.
        for key, old in list(_volumes.items()):
            if key not in seen:
                _user_unmounted.discard(key)
                if old.get("device_id"):
                    db.x("UPDATE devices SET last_seen = ? WHERE id = ?", (db.now(), old["device_id"]), quiet=True)
                if old.get("system_mount") and not old["fake"]:
                    try:
                        _unmount(old, lazy=True)
                    except Exception:
                        pass
        _volumes.clear()
        _volumes.update({v["key"]: v for v in vols})
    hub.poke()


def volume_for(device_id: str):
    with _lock:
        for v in _volumes.values():
            if v.get("device_id") == device_id:
                return dict(v)
    return None


def mountpoint(device_id: str):
    v = volume_for(device_id)
    return Path(v["system_mount"]) if v and v.get("system_mount") else None


def _usage(path):
    try:
        u = shutil.disk_usage(path)
        return {"total": u.total, "used": u.used, "free": u.free}
    except OSError:
        return None


def reread_stale():
    """After an upgrade some files must be read again (db.upgrade_rows). Mounting a DAP does
    that; this is for one that was mounted already. Its blank tags must not reach an edit."""
    for d in db.q("SELECT DISTINCT device_id AS id FROM tracks WHERE mtime = 0"):
        mp = mountpoint(d["id"])
        if mp:
            request_scan(d["id"], Path(mp))


def request_scan(device_id: str, mp: Path):
    """Re-read the DAP's contents in the background (skips unchanged files)."""
    if any(j["kind"] == "scan" for j in jobs.active(device_id)):
        return
    jobs.submit(device_id, "scan", lambda j: index.scan(device_id, mp, j), device_id=device_id)


def _place(v: dict | None) -> dict:
    return {"unit": v["unit"], "lun": v["lun"], "slots": v["slots"]} if v else {"unit": None, "lun": 0, "slots": 1}


def listing() -> list[dict]:
    """Registered devices (connected or not) followed by unregistered volumes."""
    rows = db.q("""SELECT d.*, (SELECT COUNT(*) FROM albums a WHERE a.device_id = d.id) AS album_count,
                    (SELECT COUNT(*) FROM tracks t WHERE t.device_id = d.id) AS track_count,
                    (SELECT COUNT(*) FROM tracks t WHERE t.device_id = d.id AND t.gain IS NULL) AS unmeasured
                    FROM devices d ORDER BY created_at""")
    with _lock:
        vols = sorted(_volumes.values(), key=lambda v: (v["unit"], v["lun"]))
    # The volumes of one body next to each other, the internal memory first.
    first = {}
    for i, r in enumerate(rows):
        v = next((v for v in vols if v.get("device_id") == r["id"]), None)
        first.setdefault(v["unit"] if v else r["id"], i)
        r["_at"] = (first[v["unit"]], v["lun"]) if v else (i, 0)
    rows.sort(key=lambda r: r.pop("_at"))
    out = []
    for r in rows:
        v = next((v for v in vols if v.get("device_id") == r["id"]), None)
        mp = v.get("system_mount") if v else None
        out.append({
            **r, "automount": bool(r["automount"]), "convert_uploads": bool(r["convert_uploads"]), "registered": True,
            "backup_music": bool(r["backup_music"]), "playable": transcode.playable(r["playable"]),
            "connected": v is not None, "mounted": bool(mp),
            "key": v["key"] if v else None, "fstype": v["fstype"] if v else "",
            "label": v["label"] if v else "", "size": v["size"] if v else 0,
            **_place(v), "unmeasured": r["unmeasured"],
            # Last known usage stays visible while the DAP is away.
            "usage": (_usage(mp) if mp else None) or ({"total": r["usage_total"], "used": r["usage_used"],
                      "free": r["usage_total"] - r["usage_used"]} if r["usage_total"] else None),
            "fake": bool(v and v["fake"]),
        })
    for v in vols:
        if v.get("device_id"):
            continue
        out.append({
            "id": None, "registered": False, "connected": True, "mounted": bool(v["system_mount"]),
            "key": v["key"], "vendor": v["vendor"], "model": v["model"], "label": v["label"],
            "fstype": v["fstype"], "size": v["size"], "likely_dap": v["likely_dap"],
            **_place(v), "usb_id": v["usb_id"], "usage": None, "fake": v["fake"],
        })
    return out


def register(key: str, fields: dict | None = None) -> str:
    """Register a volume, with the settings chosen on the setup screen."""
    with _lock:
        v = _volumes.get(key)
    if not v:
        raise KeyError(key)
    count = db.one("SELECT COUNT(*) AS n FROM devices")["n"]
    dev_id = db.new_id()
    nickname = (fields or {}).get("nickname") or v["model"] or v["label"] or "DAP"
    cfg = settings.get_all()
    db.x("""INSERT INTO devices (id, fs_uuid, usb_serial, nickname, vendor, model, usb_id,
            color, music_root, path_template, playlist_dir, created_at, last_seen)
            VALUES (?,?,?,?,?,?,?,?,?,?,?,?,?)""",
         (dev_id, v["fs_uuid"], v["usb_serial"], nickname, v["vendor"], v["model"],
          v["usb_id"], count % 8, cfg["default_root"], cfg["default_template"],
          cfg["default_playlist_dir"], db.now(), db.now()))
    if fields:
        allowed = {"color", "music_root", "path_template", "default_format", "convert_uploads",
                   "playlist_dir", "playlist_sep", "playlist_ext", "playlist_enc", "playlist_paths", "automount",
                   "playable"}
        db.update("devices", dev_id, {k: v2 for k, v2 in fields.items() if k in allowed}, allowed)
    _user_unmounted.discard(key)
    scan()
    if not volume_for(dev_id):
        # Registered but not recognised as connected: say so instead of silently
        # sending the user back to "new DAP found", and leave no orphan row.
        db.x("DELETE FROM devices WHERE id = ?", (dev_id,))
        raise RuntimeError("could not identify this volume after registering it")
    mp = mountpoint(dev_id)
    if mp:
        request_scan(dev_id, mp)
    return dev_id


def mount(device_id: str):
    with _lock:
        v = next((v for v in _volumes.values() if v.get("device_id") == device_id), None)
        if not v:
            raise KeyError(device_id)
        _user_unmounted.discard(v["key"])
        _mount(v, device_id)
    scan()
    mp = mountpoint(device_id)
    if mp:
        request_scan(device_id, mp)


def unmount(device_id: str):
    with _lock:
        v = next((v for v in _volumes.values() if v.get("device_id") == device_id), None)
        if not v:
            raise KeyError(device_id)
        _user_unmounted.add(v["key"])
        _unmount(v)
        v["system_mount"] = None
    scan()


def body(device_id: str) -> list[str]:
    """This volume and the other registered ones in the same DAP."""
    with _lock:
        v = next((v for v in _volumes.values() if v.get("device_id") == device_id), None)
        if not v:
            raise KeyError(device_id)
        rest = sorted((o for o in _volumes.values() if o["unit"] == v["unit"] and o.get("device_id")), key=lambda o: o["lun"])
        return [o["device_id"] for o in rest]


def forget(device_id: str):
    v = volume_for(device_id)
    if v and v.get("system_mount"):
        unmount(device_id)
    db.x("DELETE FROM devices WHERE id = ?", (device_id,))
    scan()


# Rescan when a block device comes or goes (uevent) or the mount table
# changes. Without uevents (other container setups, fake devices) fall back
# to polling every SCAN_INTERVAL; with them, a slow safety rescan is enough.
SAFETY_RESCAN = 60
_rescan = threading.Event()


def _is_disk_event(ev: dict) -> bool:
    return (ev.get("SUBSYSTEM") == "block" and ev.get("ACTION") in ("add", "remove", "change")
            and not ev.get("DEVNAME", "").startswith("sr"))


def _watch_mounts():
    """/proc/self/mounts reports POLLPRI whenever the mount table changes."""
    try:
        f = open("/proc/self/mounts", "rb")
    except OSError:
        return
    p = select.poll()
    p.register(f, select.POLLPRI | select.POLLERR)
    while True:
        p.poll()
        f.seek(0)
        f.read()
        _rescan.set()


def start_monitor():
    MOUNT_ROOT.mkdir(parents=True, exist_ok=True)
    uevent.subscribe(_is_disk_event, lambda _ev: _rescan.set())
    threading.Thread(target=_watch_mounts, daemon=True, name="mount-watch").start()
    interval = SAFETY_RESCAN if uevent.available() and not FAKE_DEVICES else SCAN_INTERVAL

    def loop():
        followup = False
        while True:
            woke = _rescan.wait(1.5 if followup else interval)
            if woke:
                # A plugged disk sends a burst (disk, then partitions); let it settle.
                time.sleep(0.5)
            _rescan.clear()
            try:
                scan()
            except Exception:
                log.exception("scan failed")
            # Partitions and their labels can appear a moment after the disk.
            followup = woke and not followup

    threading.Thread(target=loop, daemon=True, name="device-monitor").start()
