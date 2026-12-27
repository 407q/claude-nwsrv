"""In-memory jobs. Each lane (a device id, or "cd") has a worker thread and a
lock: background jobs and quick synchronous edits on the same DAP never write
at the same time, while different DAPs proceed in parallel."""
import logging
import queue
import threading
import time
import traceback

from . import db, hub

log = logging.getLogger("dapdock.jobs")

_jobs: dict[str, dict] = {}
_lanes: dict[str, queue.Queue] = {}
_locks: dict[str, threading.RLock] = {}
_lock = threading.Lock()


class Job:
    def __init__(self, rec):
        self.rec = rec

    def progress(self, value: float, detail: str | None = None):
        self.rec["progress"] = max(0.0, min(1.0, value))
        if detail is not None:
            self.rec["detail"] = detail
        hub.poke()


    def cancelled(self) -> bool:
        return bool(self.rec.get("cancel"))


def lane_lock(lane: str) -> threading.RLock:
    with _lock:
        return _locks.setdefault(lane, threading.RLock())


def _worker(lane: str, q: queue.Queue):
    while True:
        rec, fn = q.get()
        rec["state"] = "running"
        rec["started"] = time.time()
        hub.poke()
        try:
            with lane_lock(lane):
                result = fn(Job(rec))
            rec["state"], rec["progress"] = "done", 1.0
            if isinstance(result, dict):
                rec.update(result)
        except Exception as e:
            log.error("job %s failed: %s\n%s", rec["id"], e, traceback.format_exc())
            rec["state"], rec["error"] = "error", str(e)
        rec["finished"] = time.time()
        db.bump()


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
    hub.poke()
    return rec


def listing() -> list[dict]:
    cutoff = time.time() - 30
    with _lock:
        for jid in [j for j, r in _jobs.items() if r["state"] == "done" and r.get("finished", 0) < cutoff]:
            del _jobs[jid]
        return sorted((dict(r) for r in _jobs.values()), key=lambda r: r["created"])


def dismiss(job_id: str):
    with _lock:
        r = _jobs.get(job_id)
        if r and r["state"] in ("done", "error"):
            del _jobs[job_id]
    hub.poke()


def cancel(lane: str, timeout=15):
    """Ask the lane's jobs to stop, and wait until they have. Only for jobs that look at `cancelled`."""
    with _lock:
        for r in _jobs.values():
            if r["lane"] == lane and r["state"] in ("queued", "running"):
                r["cancel"] = True
    end = time.time() + timeout
    while active(lane) and time.time() < end:
        time.sleep(0.05)


def active(lane=None) -> list[dict]:
    with _lock:
        return [dict(r) for r in _jobs.values() if r["state"] in ("queued", "running")
                and (lane is None or r["lane"] == lane)]
