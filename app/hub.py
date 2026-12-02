"""Pushes what changes on its own (devices, jobs, CD, the revision counter)
to the UI over Server-Sent Events.

Anything that may have changed that state calls `poke()`. One publisher
thread coalesces pokes, builds the snapshot once and sends it to every open
page, only when it differs from the last one. Nothing is read from hardware
here: devices and the CD drive are watched by their own modules, which poke
when they see a change."""
import asyncio
import json
import logging
import threading
import time

log = logging.getLogger("dapdock.hub")

MIN_GAP = 0.25     # at most 4 pushes a second (job progress)
IDLE_TICK = 10     # rebuild anyway now and then (finished jobs age out)
KEEPALIVE = 20

_wake = threading.Event()
_subs: set = set()   # (loop, asyncio.Queue)
_subs_lock = threading.Lock()
_last: str | None = None
_snapshot = None


def poke():
    _wake.set()


def _put_latest(q: asyncio.Queue, data: str):
    if q.full():
        q.get_nowait()   # a slow page only needs the newest state
    q.put_nowait(data)


def _encode(snap) -> str:
    return json.dumps(snap, separators=(",", ":"), ensure_ascii=False)


def start(snapshot):
    global _snapshot
    _snapshot = snapshot

    def loop():
        global _last
        sent = 0.0
        while True:
            _wake.wait(IDLE_TICK)
            gap = MIN_GAP - (time.monotonic() - sent)
            if gap > 0:
                time.sleep(gap)
            _wake.clear()
            with _subs_lock:
                subs = list(_subs)
            if not subs:
                _last = None
                continue
            try:
                data = _encode(snapshot())
            except Exception:
                log.exception("snapshot failed")
                continue
            if data == _last:
                continue
            _last, sent = data, time.monotonic()
            for lp, q in subs:
                try:
                    lp.call_soon_threadsafe(_put_latest, q, data)
                except RuntimeError:
                    pass   # that page's loop is gone

    threading.Thread(target=loop, daemon=True, name="hub").start()


async def stream():
    """The body of GET /api/events: the current state first, then changes."""
    global _last
    loop = asyncio.get_running_loop()
    q: asyncio.Queue = asyncio.Queue(maxsize=1)
    sub = (loop, q)
    with _subs_lock:
        _subs.add(sub)
    try:
        first = _last
        if first is None:
            first = _last = _encode(await asyncio.to_thread(_snapshot))
        yield f"retry: 2000\ndata: {first}\n\n"
        while True:
            try:
                data = await asyncio.wait_for(q.get(), KEEPALIVE)
            except asyncio.TimeoutError:
                yield ": keep-alive\n\n"
                continue
            yield f"data: {data}\n\n"
    finally:
        with _subs_lock:
            _subs.discard(sub)
