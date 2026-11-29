"""Tiny in-memory job system. One worker thread per lane (a device, or the CD
drive), so two transfers to the same DAP never interleave writes while
different DAPs and ripping proceed in parallel."""
import logging
import queue
import threading
import time
import traceback

from . import db

log = logging.getLogger("dapdock.jobs")

_jobs: dict[str, dict] = {}
_lanes: dict[str, queue.Queue] = {}
_lock = threading.Lock()


class Job:
    def __init__(self, rec):
        self.rec = rec

    def progress(self, value: float, detail: str | None = None):
        self.rec["progress"] = max(0.0, min(1.0, value))
        if detail is not None:
            self.rec["detail"] = detail


def _worker(lane: str, q: queue.Queue):
    while True:
        rec, fn = q.get()
        rec["state"] = "running"
        rec["started"] = time.time()
        try:
            result = fn(Job(rec))
            rec["state"], rec["progress"] = "done", 1.0
            if isinstance(result, dict):
                rec.update(result)
        except Exception as e:
            log.error("job %s failed: %s\n%s", rec["id"], e, traceback.format_exc())
            rec["state"], rec["error"] = "error", str(e)
        rec["finished"] = time.time()


def submit(lane: str, kind: str, fn, **meta) -> dict:
    rec = {"id": db.new_id(), "kind": kind, "lane": lane, "state": "queued",
           "progress": 0.0, "detail": "", "error": "", "created": time.time(), **meta}
    with _lock:
        _jobs[rec["id"]] = rec
        if lane not in _lanes:
            _lanes[lane] = queue.Queue()
            threading.Thread(target=_worker, args=(lane, _lanes[lane]), daemon=True,
                             name=f"lane-{lane}").start()
        _lanes[lane].put((rec, fn))
    return rec


def listing() -> list[dict]:
    cutoff = time.time() - 30   # finished jobs linger briefly so the UI can show completion
    with _lock:
        for jid in [j for j, r in _jobs.items()
                    if r["state"] == "done" and r.get("finished", 0) < cutoff]:
            del _jobs[jid]
        return sorted((dict(r) for r in _jobs.values()), key=lambda r: r["created"])


def dismiss(job_id: str):
    with _lock:
        r = _jobs.get(job_id)
        if r and r["state"] in ("done", "error"):
            del _jobs[job_id]


def active_for(album_id=None, device_id=None):
    with _lock:
        return [dict(r) for r in _jobs.values() if r["state"] in ("queued", "running")
                and (album_id is None or r.get("album_id") == album_id)
                and (device_id is None or r.get("device_id") == device_id)]
