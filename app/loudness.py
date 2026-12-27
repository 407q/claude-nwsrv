"""Loudness, as ReplayGain 2.0: how far each track, and each album as a whole,
is from -18 LUFS. Only tags are written; the audio is never changed.

ffmpeg's ebur128 filter gives the loudness of every 400 ms block (EBU R128,
one block each 100 ms). The gating is done here, over the blocks of one track
and over those of the whole album, so the album value is exact.

New music is measured in the tray. What is already on a DAP is measured on
request; that reads every file over USB, so it runs outside the DAP's lane (edits
go on meanwhile), and stops at once when the DAP is to be ejected. The tracks
done by then keep their values, and the next run goes on with the rest.
"""
import logging
import math
import subprocess
import threading
from pathlib import Path

from . import db, jobs, settings, tags

log = logging.getLogger("dapdock.loudness")

REFERENCE = -18.0
_stage_lock = threading.RLock()


class Cancelled(Exception):
    pass


def blocks(path: Path, stop=None) -> tuple[list[float], float]:
    """-> (loudness of each block in LUFS, sample peak where 1.0 is full scale)"""
    p = subprocess.Popen(
        ["ffmpeg", "-nostdin", "-v", "error", "-i", str(path), "-map", "0:a:0", "-af",
         "ebur128=metadata=1:peak=sample,ametadata=mode=print:file=-", "-f", "null", "-"],
        stdout=subprocess.PIPE, stderr=subprocess.DEVNULL, text=True)
    out, peak = [], 0.0
    try:
        for line in p.stdout:
            key, _, val = line.partition("=")
            if key == "lavfi.r128.M":
                out.append(float(val))
                if stop and stop():
                    raise Cancelled
            elif key.startswith("lavfi.r128.sample_peak"):
                peak = max(peak, float(val))
    finally:
        if p.poll() is None:
            p.kill() if stop and stop() else None
        p.stdout.close()
        code = p.wait()
    if code:
        raise RuntimeError(f"ffmpeg could not read {path.name}")
    return out[3:], peak        # the first three windows are not full yet


def integrated(bl: list[float]) -> float | None:
    """Gated loudness (ITU-R BS.1770-4); None for silence."""
    def mean(xs):
        return 10 * math.log10(sum(10 ** (x / 10) for x in xs) / len(xs))
    loud = [x for x in bl if x > -70]
    if not loud:
        return None
    floor = mean(loud) - 10
    return mean([x for x in loud if x > floor])


def gain_of(bl: list[float]) -> float:
    lufs = integrated(bl)
    # Silence, or a clip shorter than one block: nothing to correct.
    return 0.0 if lufs is None else round(max(-51.0, min(51.0, REFERENCE - lufs)), 2)


def _measure(files: list[tuple[str, Path]], step=None, stop=None) -> dict[str, dict]:
    """One album. -> {id: the four values}; files that cannot be read are left out."""
    got, every, top = {}, [], 0.0
    for tid, path in files:
        if stop and stop():
            raise Cancelled
        try:
            bl, peak = blocks(path, stop)
        except (OSError, RuntimeError) as e:
            log.warning("%s", e)
            continue
        finally:
            if step:
                step()
        got[tid] = {"gain": gain_of(bl), "peak": peak}
        every += bl
        top = max(top, peak)
    album = gain_of(every)
    return {tid: {**v, "album_gain": album, "album_peak": top} for tid, v in got.items()}


# ---------------------------------------------------------------- the tray

def measure_stage(aid: str, job=None, stop=None):
    """Measure an album in the tray, unless all of it has values already (its files came with them)."""
    from . import tray
    with _stage_lock:
        rows = db.q("SELECT * FROM stage_tracks WHERE album_id = ? ORDER BY disc, track", (aid,))
        if all(r["gain"] is not None for r in rows):
            return
        done = [0]

        def step():
            done[0] += 1
            if job:
                job.progress(done[0] / len(rows))
        for tid, v in _measure([(r["id"], tray.file_of(r)) for r in rows], step, stop).items():
            r = next(r for r in rows if r["id"] == tid)
            try:
                tags.write_gain(tray.file_of(r), **v)
            except Exception as e:      # deleted meanwhile, or not taggable: it goes without
                log.warning("gain of %s: %s", r["name"], e)
                continue
            db.x("UPDATE stage_tracks SET gain = ?, album_gain = ? WHERE id = ?", (v["gain"], v["album_gain"], tid))


def submit_stage(aids: list[str]):
    if not settings.get("measure"):
        return
    for aid in aids:
        a = db.one("SELECT title FROM stage_albums WHERE id = ?", (aid,))
        todo = db.one("SELECT COUNT(*) AS n FROM stage_tracks WHERE album_id = ? AND gain IS NULL", (aid,))["n"]
        if a and todo:
            jobs.submit("measure", "measure", lambda j, aid=aid: measure_stage(aid, j), stage_id=aid, title=a["title"])


# ---------------------------------------------------------------- a DAP

def todo(device_id: str) -> int:
    return db.one("SELECT COUNT(*) AS n FROM tracks WHERE device_id = ? AND gain IS NULL", (device_id,))["n"]


def _measure_device(job, device_id: str):
    from . import ops
    albums = [r["album_id"] for r in db.q(
        """SELECT t.album_id, a.albumartist, a.title FROM tracks t JOIN albums a ON a.id = t.album_id
           WHERE t.device_id = ? AND t.gain IS NULL GROUP BY t.album_id ORDER BY a.albumartist, a.title""", (device_id,))]
    marks = ",".join("?" * len(albums))
    total = db.one(f"SELECT COUNT(*) AS n FROM tracks WHERE album_id IN ({marks})", tuple(albums))["n"] or 1
    n = [0]
    skipped = 0

    def step():
        n[0] += 1
        job.progress(n[0] / total, f"{n[0]}/{total}")
    try:
        for aid in albums:
            mp = ops.mountpoint(device_id)
            rows = db.q("SELECT id, path FROM tracks WHERE album_id = ? ORDER BY disc, track", (aid,))
            got = _measure([(r["id"], mp / r["path"]) for r in rows], step, job.cancelled)
            skipped += len(rows) - len(got)
            with ops.locked(device_id):
                if job.cancelled():
                    raise Cancelled
                mp = ops.mountpoint(device_id)
                for tid, v in got.items():
                    t = db.one("SELECT path FROM tracks WHERE id = ?", (tid,))   # it may have moved or gone
                    if not t:
                        continue
                    f = mp / t["path"]
                    try:
                        tags.write_gain(f, **v)
                        st = f.stat()
                    except Exception as e:
                        log.warning("gain of %s: %s", t["path"], e)
                        skipped += 1
                        continue
                    db.x("UPDATE tracks SET gain = ?, album_gain = ?, size = ?, mtime = ? WHERE id = ?",
                         (v["gain"], v["album_gain"], st.st_size, st.st_mtime, tid))
    except Cancelled:
        return {"cancelled": True}
    if skipped:
        raise RuntimeError(f"{skipped} 曲は読み書きできませんでした")
    return {}


def _lane(device_id: str) -> str:
    return f"measure:{device_id}"


def submit_device(device_id: str):
    for j in jobs.active(_lane(device_id)):
        return j
    return jobs.submit(_lane(device_id), "measure", lambda j: _measure_device(j, device_id), device_id=device_id, title="")


def stop_device(device_id: str):
    """Stop measuring and wait until no file of the DAP is open any more."""
    jobs.cancel(_lane(device_id))
