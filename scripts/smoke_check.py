"""Check a DapDock that scripts/demo_seed.py has just filled. Used by CI.

    python scripts/smoke_check.py http://localhost:8080 /path/to/dap1 /path/to/dap2

Waits for the write jobs to finish, then checks what the seed should have left:
two registered DAPs holding 13 albums between them, two albums still in the
tray, four playlists on the first DAP with no missing tracks, the files on the
simulated DAPs' disks, fuzzy search, and a backup made from all of it.
Exits non-zero with a message on the first thing that is wrong.
"""
import json
import os
import subprocess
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

    # What a DAP plays: tray and transfer both bring files within it, and tags come along.
    a, b = devs[0]["id"], devs[1]["id"]
    call("PATCH", f"/api/devices/{b}", {"playable": {"wav": {"rate": 48000, "bits": 16}, "mp3": {"rate": 48000}}, "default_format": "keep"})
    got = next(d for d in call("GET", "/api/state")["devices"] if d["id"] == b)["playable"]
    check(got == {"wav": {"rate": 48000, "bits": 16}, "mp3": {"rate": 48000, "bits": 0}}, "the playable formats are stored")
    plan = {t["title"]: t["plan"] for t in call("GET", f"/api/tray?device={b}")}
    check(all(p == ["wav"] for p in plan.values()), f"the tray says what will be written (got {plan})")
    call("POST", f"/api/tray/{tray[0]['id']}/commit", {"device": b})
    wait_jobs("write")
    alb = next(x for x in call("GET", f"/api/devices/{b}/albums") if x["title"] == tray[0]["title"])
    trs = call("GET", f"/api/albums/{alb['id']}")["tracks"]
    check(all((t["codec"], t["bits"]) == ("WAV", 16) and t["sample_rate"] <= 48000 and t["title"] for t in trs),
          "FLAC became WAV within the limits, with its titles")
    t = trs[0]
    call("PATCH", f"/api/tracks/{t['id']}", {"title": "書き換え"})
    call("POST", f"/api/devices/{b}/scan")
    wait_jobs("scan")
    t2 = call("GET", f"/api/tracks/{t['id']}")
    check((t2["title"], t2["artist"], t2["album"]) == ("書き換え", t["artist"], tray[0]["title"]), "a WAV keeps its tags through an edit and a scan")
    flac = next(x for x in albums[b] if x["codecs"] == "FLAC")
    call("PATCH", f"/api/devices/{a}", {"playable": {"aac": {"rate": 48000}, "alac": {"rate": 48000, "bits": 16}}})
    pre = call("POST", "/api/transfer/preview", {"to": a, "albums": [flac["id"]]})
    check(pre["converted"] == pre["tracks"] == flac["track_count"] and pre["formats"] == ["alac"], f"the transfer preview (got {pre})")
    call("POST", "/api/transfer", {"from": b, "to": a, "albums": [flac["id"]], "convert": False})
    wait_jobs("transfer")
    sent = next(x for x in call("GET", f"/api/devices/{a}/albums") if x["title"] == flac["title"])
    check(sent["codecs"] == "ALAC" and sent["track_count"] == flac["track_count"], f"sent as ALAC (got {sent['codecs']})")

    # Loudness: the tray measures by itself, a DAP on request, and only tags change.
    left = call("GET", f"/api/tray?device={b}")
    stage = call("GET", f"/api/tray/{left[0]['id']}")["tracks"]
    check(all(t["gain"] is not None and t["album_gain"] is not None for t in stage), "the tray measured what came in")
    dev = lambda i: next(d for d in call("GET", "/api/state")["devices"] if d["id"] == i)
    check(dev(a)["unmeasured"] == dev(b)["unmeasured"] == 0, "what was written from the tray has its values")
    if DAP_DIRS:
        for f in list(DAP_DIRS[1].rglob("*.wav"))[:3]:
            tmp = f.with_suffix(".tmp.wav")
            subprocess.run(["ffmpeg", "-v", "error", "-y", "-i", str(f), "-map_metadata", "-1", "-metadata", f"title={f.stem}", str(tmp)], check=True)
            os.replace(tmp, f)
        call("POST", f"/api/devices/{b}/scan")
        wait_jobs("scan")
        check(dev(b)["unmeasured"] == 3, f"files without values are counted (got {dev(b)['unmeasured']})")
        call("POST", f"/api/devices/{b}/measure")
        wait_jobs("measure")
        check(dev(b)["unmeasured"] == 0, "measuring leaves none")
        call("POST", f"/api/devices/{b}/scan")
        wait_jobs("scan")
        check(dev(b)["unmeasured"] == 0, "the values are in the files")

    # Ejecting one volume ejects the body it is in; mounting brings all of it back.
    call("POST", f"/api/devices/{b}/unmount")
    check(not dev(a)["mounted"] and not dev(b)["mounted"], "both volumes of the DAP are unmounted together")
    call("POST", f"/api/devices/{a}/mount")
    check(dev(a)["mounted"] and dev(b)["mounted"], "and mounted together")
    wait_jobs("scan")

    # Music in backups, per DAP.
    size = call("GET", "/api/settings")["_info"]
    call("PATCH", f"/api/devices/{a}", {"backup_music": False})
    now = call("GET", "/api/settings")["_info"]
    check(now["music_bytes"] == size["music_by_device"][b] and size["music_bytes"] > now["music_bytes"], "the estimate leaves that DAP out")
    call("POST", "/api/backups", {})
    wait_jobs("backup", timeout=300)
    newest = max((x for x in call("GET", "/api/backups") if x["kind"] == "manual"), key=lambda x: x["created"])
    check({d["id"]: bool(d["folder"]) for d in newest["devices"]} == {a: False, b: True}, "only the other DAP's music is in the backup")

    print("all checks passed")


if __name__ == "__main__":
    main()
