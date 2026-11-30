"""Fill a running DapDock (started with DAPDOCK_FAKE_DEVICES) with mock albums.

    python scripts/demo_seed.py http://localhost:8080

Generates short sine-wave FLAC/MP3 files and abstract cover art, uploads them
to the tray, registers every simulated device, writes most albums to the DAPs
(leaving two in the tray) and creates a few playlists. Needs ffmpeg and Pillow.
"""
import json
import random
import subprocess
import sys
import tempfile
import time
import urllib.request
from pathlib import Path

from PIL import Image, ImageDraw

BASE = (sys.argv[1] if len(sys.argv) > 1 else "http://localhost:8080").rstrip("/")

ALBUMS = [
    ("Night Drive", "Aoi Lane", 2021, "City Pop", ["#1d2b53", "#ff6b6b", "#ffd166"]),
    ("Glass Harbor", "Kaito Mori", 2019, "Ambient", ["#e9e4d8", "#2a6f97", "#014f86"]),
    ("Low Tide", "Sora Hayes", 2022, "Folk", ["#2f6f6a", "#e0c9a6", "#f4f1de"]),
    ("百年の灯", "みずの", 2015, "J-Pop", ["#b23a48", "#fcb9b2", "#461220"]),
    ("Analog Bloom", "The Quiet Hours", 2023, "Indie", ["#f1e9da", "#e07a5f", "#3d405b"]),
    ("Meridian", "Lena Park", 2020, "Electronic", ["#3b3f8f", "#9aa5ff", "#0b0c2a"]),
    ("静かな部屋", "Hana Ogawa", 2018, "Piano", ["#6b4f3a", "#d8c3a5", "#2b2118"]),
    ("Polaris", "Northbound", 2024, "Post-Rock", ["#111111", "#f5f5f5", "#6c757d"]),
    ("Saltwater Letters", "Mika Ito", 2017, "Singer-Songwriter", ["#90e0ef", "#0077b6", "#caf0f8"]),
    ("夏の終わりのソナタ", "月島 澪", 2003, "Classical", ["#ffb703", "#fb8500", "#023047"]),
    ("Paper Moon", "Mika Ito", 2016, "Jazz", ["#22223b", "#f2e9e4", "#c9ada7"]),
    ("Fieldwork", "Yuto Sato Trio", 2022, "Jazz", ["#606c38", "#fefae0", "#bc6c25"]),
    ("Neon Garden", "KIRA", 2025, "Electronic", ["#0d0221", "#ff2a6d", "#05d9e8"]),
    ("Slow Orbit", "Aoi Lane", 2024, "City Pop", ["#ffcad4", "#9d8189", "#3a3042"]),
    # A compilation: no album artist tag, a different artist on every track.
    ("Summer Hits 2024", None, 2024, "Pop", ["#ff7b54", "#ffd56f", "#939b62"]),
]
COMPILATION = ["Aoi Lane", "Kaito Mori", "Hana Ogawa", "Lena Park", "KIRA", "Mika Ito"]
TITLES = ["Midnight Signal", "Harbor Lights", "Paper Planes", "Undertow", "雨上がりの坂道", "Weightless",
          "Northern Line", "夜明け前", "Static Bloom", "Driftwood", "Afterglow", "ひかりの粒", "Satellite",
          "Slow Motion", "Blue Hour", "Tidal", "月の裏側", "Window Seat", "Low Light", "Echo Park",
          "Silver Lining", "Lantern", "春を待つ", "Wildflower", "Overpass", "Glasshouse", "Neon Rain",
          "Small Hours", "遠い街", "Firefly", "Long Way Home", "Monochrome", "Velvet", "Cold Coffee",
          "白い息", "Parallel", "Rooftop", "Mirage", "Shoreline", "風の通り道", "Daydream", "Orbit"]
# Guest spots: (album, track number) -> track artist. They show up under that person in the artist view.
GUESTS = {("Night Drive", 3): "Aoi Lane feat. KIRA", ("Meridian", 2): "Lena Park feat. Kaito Mori"}


def cover(path: Path, colors, seed):
    rnd = random.Random(seed)
    img = Image.new("RGB", (900, 900), colors[0])
    d = ImageDraw.Draw(img)
    kind = seed % 4
    if kind == 0:   # sun
        r = rnd.randint(180, 280)
        cx, cy = rnd.randint(250, 650), rnd.randint(250, 550)
        d.ellipse([cx - r, cy - r, cx + r, cy + r], fill=colors[1])
        d.rectangle([0, 620, 900, 900], fill=colors[2])
    elif kind == 1:  # stripes
        for i in range(0, 900, 90):
            d.rectangle([0, i, 900, i + 36], fill=colors[1 + (i // 90) % 2])
    elif kind == 2:  # blocks
        for _ in range(7):
            x, y = rnd.randint(0, 700), rnd.randint(0, 700)
            d.rectangle([x, y, x + rnd.randint(80, 320), y + rnd.randint(80, 320)], fill=rnd.choice(colors[1:]))
    else:           # rings
        for i, r in enumerate(range(420, 40, -60)):
            d.ellipse([450 - r, 450 - r, 450 + r, 450 + r], outline=colors[1 + i % 2], width=18)
    img.save(path, "JPEG", quality=90)


def ffmpeg(*args):
    subprocess.run(["ffmpeg", "-v", "error", "-y", *args], check=True)


def post_multipart(url, fields):
    boundary = "----dapdock-demo"
    body = bytearray()
    for name, value, filename in fields:
        body += f"--{boundary}\r\n".encode()
        if filename:
            body += f'Content-Disposition: form-data; name="{name}"; filename="{filename}"\r\n'.encode()
            body += b"Content-Type: application/octet-stream\r\n\r\n" + value + b"\r\n"
        else:
            body += f'Content-Disposition: form-data; name="{name}"\r\n\r\n'.encode() + value.encode() + b"\r\n"
    body += f"--{boundary}--\r\n".encode()
    req = urllib.request.Request(url, data=bytes(body), method="POST",
                                 headers={"Content-Type": f"multipart/form-data; boundary={boundary}"})
    return json.load(urllib.request.urlopen(req))


def call(method, path, body=None):
    data = json.dumps(body).encode() if body is not None else None
    req = urllib.request.Request(BASE + path, data=data, method=method,
                                 headers={"Content-Type": "application/json"} if data else {})
    return json.load(urllib.request.urlopen(req))


def main():
    work = Path(tempfile.mkdtemp(prefix="dapdock-demo-"))
    for n, (title, artist, year, genre, colors) in enumerate(ALBUMS):
        d = work / str(n)
        d.mkdir()
        cover(d / "cover.jpg", colors, n)
        fields = [("files", (d / "cover.jpg").read_bytes(), "cover.jpg"), ("paths", f"{title}/cover.jpg", None)]
        hires = n % 3 == 0
        for t in range(1, random.Random(n).randint(5, 11)):
            ext = "mp3" if n == 10 else "flac"
            f = d / f"{t:02}.{ext}"
            ffmpeg("-f", "lavfi", "-i", f"sine=frequency={180 + t * 40}:duration=1", "-ac", "2",
                   "-ar", "96000" if hires and ext == "flac" else "44100",
                   *(["-sample_fmt", "s32"] if hires and ext == "flac" else []),
                   "-metadata", f"title={TITLES[(n * 7 + t * 3) % len(TITLES)]}",
                   "-metadata", f"artist={GUESTS.get((title, t)) or artist or COMPILATION[t % len(COMPILATION)]}",
                   *(["-metadata", f"album_artist={artist}"] if artist else []),
                   "-metadata", f"album={title}", "-metadata", f"track={t}",
                   "-metadata", f"date={year}", "-metadata", f"genre={genre}", str(f))
            fields += [("files", f.read_bytes(), f.name), ("paths", f"{title}/{f.name}", None)]
        post_multipart(BASE + "/api/upload", fields)["albums"]
        print("uploaded", title)

    devs = [d for d in call("GET", "/api/state")["devices"] if not d["registered"]]
    reg = []
    # The first DAP converts uploads to MP3 (as an older Walkman would want); the second keeps files as they are.
    presets = [{"color": 3, "default_format": "mp3:256", "convert_uploads": True, "music_root": "MUSIC"},
               {"color": 5, "default_format": "flac:8", "convert_uploads": False, "music_root": "MUSIC"}]
    for i, d in enumerate(sorted(devs, key=lambda d: d["key"])[:2]):   # any further DAP is left to set up by hand
        dev_id = call("POST", "/api/devices", {"key": d["key"], **presets[i]})["id"]
        reg.append(dev_id)
    time.sleep(3)  # automount + first scan
    # Write most albums to the first DAP, some to the second, leave two in the tray.
    tray = sorted(call("GET", "/api/tray"), key=lambda a: a["title"] in ("Neon Garden", "Slow Orbit"))
    for n, a in enumerate(tray[:-2]):
        target = reg[0] if n % 3 != 2 or len(reg) < 2 else reg[1]
        call("POST", f"/api/tray/{a['id']}/commit", {"device": target})
    time.sleep(15)
    if reg:
        albums = call("GET", f"/api/devices/{reg[0]}/albums")
        pick = lambda *names: [a["id"] for a in albums if a["title"] in names]
        call("POST", f"/api/devices/{reg[0]}/playlists", {"name": "夜のドライブ", "album_ids": pick("Night Drive", "Neon Garden", "Slow Orbit")})
        call("POST", f"/api/devices/{reg[0]}/playlists", {"name": "静かな朝", "album_ids": pick("静かな部屋", "Glass Harbor")})
        call("POST", f"/api/devices/{reg[0]}/playlists", {"name": "Jazz", "album_ids": pick("Paper Moon", "Fieldwork")})
        call("POST", f"/api/devices/{reg[0]}/playlists", {"name": "夏", "album_ids": pick("Summer Hits 2024", "Low Tide")})
    print("done")


if __name__ == "__main__":
    main()
