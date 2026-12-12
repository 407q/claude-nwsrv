"""Kernel uevents (netlink), so hot-plugged disks and CD changes are noticed
when they happen instead of by polling.

A privileged container in the host's user namespace receives the same
uevents as the host. Where it does not (other setups, fake devices in
development), `available()` is False and callers keep polling."""
import logging
import select
import socket
import threading

log = logging.getLogger("dapdock.uevent")

NETLINK_KOBJECT_UEVENT = 15
_subs: list = []   # (filter(dict) -> bool, callback(dict))
_lock = threading.Lock()
_ok = False


def available() -> bool:
    return _ok


def subscribe(match, callback):
    with _lock:
        _subs.append((match, callback))


def _parse(raw: bytes) -> dict | None:
    parts = raw.split(b"\0")
    if not parts or b"@" not in parts[0]:
        return None   # libudev's re-broadcasts, not the kernel's
    ev = {}
    for p in parts[1:]:
        k, sep, v = p.partition(b"=")
        if sep:
            ev[k.decode(errors="replace")] = v.decode(errors="replace")
    return ev


def start():
    global _ok
    try:
        s = socket.socket(socket.AF_NETLINK, socket.SOCK_DGRAM, NETLINK_KOBJECT_UEVENT)
        s.bind((0, 1))   # group 1: the kernel's broadcasts
    except (OSError, AttributeError) as e:
        log.info("kernel uevents unavailable (%s); falling back to polling", e)
        return
    _ok = True

    def loop():
        while True:
            select.select([s], [], [])
            try:
                ev = _parse(s.recv(65536))
            except OSError:
                continue
            if not ev:
                continue
            with _lock:
                subs = list(_subs)
            for match, cb in subs:
                try:
                    if match(ev):
                        cb(ev)
                except Exception:
                    log.exception("uevent handler failed")

    threading.Thread(target=loop, daemon=True, name="uevent").start()
