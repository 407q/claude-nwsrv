"""Check a DapDock that scripts/demo_seed.py has just filled. Used by CI.

    python scripts/smoke_check.py http://localhost:8080 /path/to/dap1 /path/to/dap2

Waits for the write jobs to finish, then checks what the seed should have left:
two registered DAPs holding 13 albums between them, two albums still in the
tray, four playlists on the first DAP with no missing tracks, the files on the
simulated DAPs' disks, fuzzy search, and a backup made from all of it.
Exits non-zero with a message on the first thing that is wrong.
"""
import json
import sys
import time
import urllib.parse
import urllib.request
from pathlib import Path

BASE = (sys.argv[1] if len(sys.argv) > 1 else "http://localhost:8080").rstrip("/")
DAP_DIRS = [Path(p) for p in sys.argv[2:]]


def call(method, path, body=None):
    data = None if body is None else json.dumps(body).encode()
    req = urllib.request.Request(BASE + path, data=data, method=method,
                                 headers={"Content-Type": "application/json"})
    with urllib.request.urlopen(req, timeout=30) as r:
        return json.load(r)


def check(cond, msg):
    if not cond:
        sys.exit(f"FAIL: {msg}")
    print(f"ok    {msg}")


def wait_jobs(kind=None, timeout=180):
    """Waits until no job (of that kind) is queued or running; fails on any failed job.
    Finished jobs leave the list after a while, so this cannot count them."""
    end = time.time() + timeout
    while True:
        jobs = [j for j in call("GET", "/api/state")["jobs"] if kind is None or j["kind"] == kind]
        failed = [j for j in jobs if j["state"] not in ("done", "queued", "running")]
        if failed:
            sys.exit("FAIL: jobs did not finish: " + json.dumps(failed, ensure_ascii=False))
        if all(j["state"] == "done" for j in jobs):
            return jobs
        if time.time() > end:
            sys.exit("FAIL: jobs still running after %ds: %s" % (timeout, json.dumps(jobs, ensure_ascii=False)))
        time.sleep(1)


def main():
    wait_jobs("write")

    devs = [d for d in call("GET", "/api/state")["devices"] if d["registered"]]
    check(len(devs) == 2, f"2 registered devices (got {len(devs)})")
    check(all(d["mounted"] for d in devs), "every registered device is mounted")

    albums = {d["id"]: call("GET", f"/api/devices/{d['id']}/albums") for d in devs}
    total = sum(len(a) for a in albums.values())
    check(total == 13, f"13 albums on the devices (got {total})")
    check(all(a["track_count"] > 0 for al in albums.values() for a in al), "every album has tracks")
    comp = [a for al in albums.values() for a in al if a["title"] == "Summer Hits 2024"]
    check(comp and comp[0]["compilation"], "the album without an album artist is a compilation")

    tray = call("GET", "/api/tray")
    check(len(tray) == 2, f"2 albums left in the tray (got {len(tray)})")

    first = devs[0]["id"]
    pls = call("GET", f"/api/devices/{first}/playlists")
    check(len(pls) == 4, f"4 playlists on the first device (got {len(pls)})")
    check(all(p["missing"] == 0 and p["count"] > 0 for p in pls), "no playlist has missing tracks")

    q = urllib.parse.quote("nite drve")
    hits = call("GET", f"/api/devices/{first}/search?q={q}")
    titles = [a["title"] for a in albums[first]]
    check("Night Drive" in titles and hits["albums"], "fuzzy search finds a misspelled album")

    if DAP_DIRS:
        audio = [p for d in DAP_DIRS for p in d.rglob("*") if p.suffix.lower() in (".flac", ".mp3")]
        tracks = sum(a["track_count"] for al in albums.values() for a in al)
        check(len(audio) == tracks, f"{tracks} audio files on the DAPs' disks (got {len(audio)})")
        m3u = [p for d in DAP_DIRS for p in d.rglob("*.m3u*")]
        check(len(m3u) == 4, f"4 playlist files on the DAPs' disks (got {len(m3u)})")

    call("POST", "/api/backups", {"music": True})
    wait_jobs("backup", timeout=300)
    # An automatic one may be there too (taken on first registration), so look for ours.
    manual = [b for b in call("GET", "/api/backups") if b["kind"] == "manual"]
    check(len(manual) == 1 and manual[0]["valid"], f"1 valid backup made by hand (got {len(manual)})")
    tracks = sum(a["track_count"] for al in albums.values() for a in al)
    saved = sum(d["tracks"] for d in manual[0]["devices"])
    check(manual[0]["music"] > 0 and saved == tracks, f"the backup holds the music of all {tracks} tracks (got {saved})")

    print("all checks passed")


if __name__ == "__main__":
    main()
