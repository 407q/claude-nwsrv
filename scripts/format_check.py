"""Check tags and conversion in every format, without a server. Run by scripts/smoke.sh.

    python scripts/format_check.py

Makes one-second files with ffmpeg (and a DSF by hand), then checks that tags
written to each format read back, that converting between any two formats keeps
every tag, and that files are brought within what a DAP plays.
"""
import os
import re
import struct
import subprocess
import sys
import tempfile
from pathlib import Path

WORK = Path(tempfile.mkdtemp(prefix="dapdock-fmt-"))
os.environ.setdefault("DAPDOCK_DATA", str(WORK / "data"))
os.environ.setdefault("DAPDOCK_BACKUP_DIR", str(WORK / "backups"))
sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

import mutagen  # noqa: E402
from mutagen.flac import Picture  # noqa: E402

from app import db, devices, loudness, tagmap, tags, transcode as tc  # noqa: E402

FLAT = {"title": "雨上がりの坂道", "artist": "Aoi Lane", "album": "Night Drive", "albumartist": "Various",
        "year": "2021", "genre": "City Pop", "composer": "みずの", "track": 3, "disc": 2}
EXTRA = {"REPLAYGAIN_TRACK_GAIN": ["-6.20 dB"], "REPLAYGAIN_ALBUM_GAIN": ["-5.10 dB"], "ISRC": ["JPXX02100001"],
         "LYRICS": ["一行目\n二行目"], "COMMENT": ["memo"], "BPM": ["120"], "COMPILATION": ["1"],
         "ALBUMARTISTSORT": ["various"], "MUSICBRAINZ_TRACKID": ["0b1c"], "MOOD": ["calm"], "MY OWN TAG": ["あ", "い"]}
JPEG = b"\xff\xd8\xff\xe0" + b"cover" * 20
BACK = b"\xff\xd8\xff\xe0" + b"back" * 20
n_ok = 0


def check(cond, msg):
    global n_ok
    if not cond:
        sys.exit(f"FAIL: {msg}")
    n_ok += 1


def tone(name, rate, *args):
    p = WORK / name
    subprocess.run(["ffmpeg", "-v", "error", "-y", "-f", "lavfi", "-i", f"sine=440:r={rate}:d=1", "-ac", "2",
                    *args, str(p)], check=True)
    return p


def dsf(name="a.dsf"):
    n = 4096 * 90
    fmt = struct.pack("<4sQIIIIIIQII", b"fmt ", 52, 1, 0, 2, 2, 2822400, 1, n * 8, 4096, 0)
    data = struct.pack("<4sQ", b"data", 12 + 2 * n) + b"\x69" * (2 * n)
    p = WORK / name
    p.write_bytes(struct.pack("<4sQQQ", b"DSD ", 28, 28 + len(fmt) + len(data), 0) + fmt + data)
    return p


def dff(name="a.dff"):
    def ck(cid, body):
        return cid + struct.pack(">Q", len(body)) + body + b"\0" * (len(body) & 1)
    prop = b"SND " + ck(b"FS  ", struct.pack(">I", 2822400)) + ck(b"CHNL", struct.pack(">H", 2) + b"SLFTSRGT") \
        + ck(b"CMPR", b"DSD " + b"\x0enot compressed\0")
    p = WORK / name
    p.write_bytes(ck(b"FRM8", b"DSD " + ck(b"FVER", b"\x01\x05\0\0") + ck(b"PROP", prop) + ck(b"DSD ", b"\x69" * 705600)))
    return p


def flat_of(p):
    r = tags.read(p)
    return {k: r[k] for k in FLAT}


def all_of(p):
    f, t = tags._open(p)
    return tags._all(p, f, t)


def pics_of(p):
    return tagmap.pictures(*tags._open(p))


def main():
    hi = [96000, "-sample_fmt", "s32"]
    files = {
        "flac": tone("a.flac", *hi), "alac": tone("a.m4a", 96000, "-c:a", "alac", "-sample_fmt", "s32p"),
        "wav": tone("a.wav", 96000, "-c:a", "pcm_s24le"), "aiff": tone("a.aiff", 96000, "-c:a", "pcm_s24be"),
        "dsf": dsf(), "dff": dff(), "mp3": tone("a.mp3", 44100), "aac": tone("b.m4a", 44100, "-c:a", "aac"),
        "vorbis": tone("a.ogg", 44100, "-c:a", "libvorbis"), "opus": tone("a.opus", 48000, "-c:a", "libopus"),
        "wavpack": tone("a.wv", 44100),
    }
    # --- what is written reads back, twice, and nothing else is lost by writing
    for name, p in files.items():
        f, t = tags._open(p)
        t = tags._writable(p, f, t)
        tagmap.put(t, {**EXTRA, "DATE": ["2021-05-04"], "ARTIST": ["Aoi Lane", "KIRA"]})
        tagmap.set_pictures(f, t, JPEG, [(4, "image/jpeg", "", BACK)])
        tags._save(p, f, t)
        for _ in range(2):
            tags.write(p, FLAT, JPEG, 9, 2)
        check(flat_of(p) == FLAT, f"{name}: tags read back ({flat_of(p)})")
        have = all_of(p)
        for k, v in EXTRA.items():
            check(have.get(k) == v, f"{name}: {k} survives editing (got {have.get(k)})")
        check(have["DATE"] == ["2021-05-04"], f"{name}: the full date stays (got {have['DATE']})")
        check(have["ARTIST"] == ["Aoi Lane", "KIRA"], f"{name}: the second artist stays (got {have['ARTIST']})")
        check((have["TRACKTOTAL"], have["DISCTOTAL"]) == (["9"], ["2"]), f"{name}: totals")
        check(tags.embedded_art(p) == JPEG, f"{name}: cover")
        if name not in ("alac", "aac", "wavpack"):
            check(len(pics_of(p)) == 2, f"{name}: the back cover stays")
        q = WORK / f"edit{p.suffix}"
        q.write_bytes(p.read_bytes())
        tags.write(q, {**FLAT, "artist": "New", "year": "", "albumartist": ""}, None)
        r = tags.read(q)
        check((r["artist"], r["year"], r["albumartist"]) == ("New", "", ""), f"{name}: changed and cleared fields")
        check(tags.embedded_art(q) is None, f"{name}: a removed cover stays removed")
    # --- every source into every format
    for name, p in files.items():
        r = tags.read(p)
        for spec in tc.ENCODERS:
            d = Path(tempfile.mkdtemp(dir=WORK))
            out = tc.convert(p, tc.normalize(spec), d, r["bits"], r["sample_rate"], None)
            tags.write(out, FLAT, JPEG, 9, 2)
            have, w = all_of(out), f"{name} → {spec}"
            check(tc.CODEC_FORMAT[tags.read(out)["codec"]] == spec, f"{w}: codec")
            check(flat_of(out) == FLAT, f"{w}: tags")
            for k, v in EXTRA.items():
                if spec == "opus" and name != "opus" and k.startswith("REPLAYGAIN"):
                    k, v = k.replace("REPLAYGAIN", "R128"), [str(round((float(v[0][:-3]) - 5) * 256))]
                check(have.get(k) == v, f"{w}: {k} (got {have.get(k)}, want {v})")
            check(have["ARTIST"] == ["Aoi Lane", "KIRA"], f"{w}: both artists")
            check(not any(tagmap.STREAM.match(k) for k in have if k not in ("ENCODER", "TSSE")), f"{w}: no encoder leftovers")
            if name in ("dsf", "dff") and spec in ("flac", "alac", "wav", "aiff"):
                got = tags.read(out)
                check((got["sample_rate"], got["bits"]) == (176400, 24), f"{w}: 176.4/24 (got {got['sample_rate']}/{got['bits']})")
    # --- Opus gain and back
    d = Path(tempfile.mkdtemp(dir=WORK))
    op = tc.convert(files["flac"], "opus:160", d, 24, 96000)
    back = all_of(tc.convert(op, "mp3:320", d))
    check(back["REPLAYGAIN_TRACK_GAIN"] == ["-6.20 dB"], f"gain through Opus and back (got {back.get('REPLAYGAIN_TRACK_GAIN')})")
    # --- loudness: our gating against ffmpeg's own figure, and the album as one long piece
    loud = tone("loud.wav", 48000, "-af", "volume='if(lt(t,0.5),0.9,0.05)':eval=frame", "-t", "1")
    quiet = tone("quiet.flac", 44100, "-af", "volume=0.1")
    both = WORK / "both.wav"
    subprocess.run(["ffmpeg", "-v", "error", "-y", "-i", str(loud), "-i", str(quiet), "-filter_complex",
                    "[1]aresample=48000[b];[0][b]concat=v=0:a=1", str(both)], check=True)

    def reference(p):
        r = subprocess.run(["ffmpeg", "-i", str(p), "-af", "ebur128", "-f", "null", "-"], capture_output=True, text=True).stderr
        return float(re.findall(r"I:\s+(-?[\d.]+) LUFS", r)[-1])
    for p in (loud, quiet, both):
        got = loudness.integrated(loudness.blocks(p)[0])
        check(abs(got - reference(p)) < 0.11, f"loudness of {p.name}: {got:.2f}, ffmpeg says {reference(p)}")
    m = loudness._measure([("a", loud), ("b", quiet)])
    album = loudness.integrated(loudness.blocks(loud)[0] + loudness.blocks(quiet)[0])
    check(m["a"]["album_gain"] == m["b"]["album_gain"] == round(-18 - album, 2) and m["a"]["gain"] != m["b"]["gain"], f"album gain ({m})")
    silent = WORK / "silent.wav"
    subprocess.run(["ffmpeg", "-v", "error", "-y", "-f", "lavfi", "-i", "anullsrc", "-t", "1", str(silent)], check=True)
    check(loudness._measure([("a", silent)])["a"]["gain"] == 0, "silence is left alone")
    for name, p in files.items():
        before = {k: v for k, v in all_of(p).items() if "GAIN" not in k and "PEAK" not in k}
        tags.write_gain(p, -7.25, 0.988, -6.5, 1.0)
        r = tags.read(p)
        check(abs(r["gain"] + 7.25) < .01 and abs(r["album_gain"] + 6.5) < .01, f"{name}: gain reads back (got {r['gain']}, {r['album_gain']})")
        check({k: v for k, v in all_of(p).items() if "GAIN" not in k and "PEAK" not in k} == before, f"{name}: measuring leaves the other tags")
    # --- a DAP with three volumes, as lsblk and sysfs show an XDP-30R with two cards (one body, one serial)
    gadget = {"type": "disk", "tran": "usb", "vendor": "Linux", "model": "File-Stor Gadget", "serial": "000000", "fstype": "exfat"}
    disks = [{**gadget, "name": n, "path": f"/dev/{n}", "uuid": u, "size": s, "label": l} for n, u, s, l in (
        ("sde", "D37A-9B25", 57_600_000_000, None), ("sdd", "067C-54AC", 12_400_000_000, "XPD-30R"), ("sdf", "2C84-D942", 57_600_000_000, None))]
    disks += [{**gadget, "name": "sdb", "path": "/dev/sdb", "fstype": None, "size": 0},
              {**gadget, "name": "sdc", "path": "/dev/sdc", "fstype": None, "children": [
                  {"name": "sdc1", "path": "/dev/sdc1", "fstype": "vfat", "uuid": None, "label": "WALKMAN", "size": 3_200_000_000}]}]
    xdp = {"unit": "1-3", "vid": "0746", "pid": "a043", "manufacturer": "O&P Innovations", "product": "XDP-30R", "serial": "000000"}
    usb = {"sdb": {"unit": "1-1", "vid": "0bda"}, "sdc": {"unit": "1-2", "vid": "054c", "manufacturer": "Sony", "product": "WALKMAN", "serial": "104386"}}
    devices._lsblk, devices._mounts, devices._probe_uuid = lambda: disks, dict, lambda dev: ""
    devices._usb_info = lambda n: usb.get(n, xdp)
    devices._lun = lambda n: {"sdd": 0, "sde": 1, "sdf": 2}.get(n, 0)
    vols = devices._real_volumes()
    got = {(v["vendor"], v["model"], v["lun"], v["slots"], v["fs_uuid"]) for v in vols if v["unit"] == "1-3"}
    check(got == {("Pioneer", "XDP-30R", 0, 3, "067C-54AC"), ("Pioneer", "XDP-30R", 1, 3, "D37A-9B25"), ("Pioneer", "XDP-30R", 2, 3, "2C84-D942")},
          f"XDP-30R: three volumes of one body (got {got})")
    check(len({v["key"] for v in vols}) == 4 and all(v["likely_dap"] for v in vols), "every volume has its own key")
    check([v["slots"] for v in vols if v["unit"] == "1-2"] == [1], "a Walkman is one volume")
    # --- rates stay in their family
    for rate, limit, want in ((352800, 192000, 176400), (176400, 96000, 88200), (88200, 48000, 44100), (384000, 192000, 192000),
                              (96000, 48000, 48000), (192000, 96000, 96000), (44100, 48000, 44100), (2822400, 176400, 176400)):
        check(tc.fit_rate(rate, limit) == want, f"{rate} within {limit} → {want} (got {tc.fit_rate(rate, limit)})")
    dxd = tone("dxd.flac", 352800, "-sample_fmt", "s32")
    r = tags.read(tc.convert(dxd, "flac:8", d, 24, 352800, {"flac": {"rate": 192000, "bits": 24}}))
    check((r["sample_rate"], r["bits"]) == (176400, 24), f"352.8k for a 192k DAP → 176.4/24 (got {r['sample_rate']}/{r['bits']})")
    r = tags.read(tc.convert(files["wav"], "wav", d, 24, 96000, {"wav": {"rate": 48000, "bits": 16}}))
    check((r["sample_rate"], r["bits"]) == (48000, 16), "WAV brought down to 48/16")
    # --- what a DAP plays
    walkman = tc.playable({"flac": {"rate": 48000, "bits": 16}, "wav": {"rate": 48000, "bits": 16}, "mp3": {}, "aac": {}})
    hires = tc.playable({**{f: {"rate": 192000, "bits": 24} for f in ("flac", "alac", "wav", "aiff")},
                         "dsd": {"rate": 5644800}, "mp3": {"rate": 48000}, "aac": {"rate": 96000}})
    for can, args, want in (
            (walkman, ("keep", "FLAC", False, 44100, 16), "keep"), (walkman, ("keep", "FLAC", False, 96000, 24), "flac:8"),
            (walkman, ("keep", "WAV", False, 96000, 24), "wav"), (walkman, ("keep", "ALAC", False, 44100, 16), "flac:8"),
            (walkman, ("keep", "DSF", False, 2822400, 1), "flac:8"), (walkman, ("keep", "OPUS", False, 48000, 0), "mp3:320"),
            (walkman, ("opus:160", "FLAC", True, 44100, 16), "flac:8"), (hires, ("keep", "DSF", False, 2822400, 1), "keep"),
            (hires, ("keep", "DSF", False, 11289600, 1), "flac:8"), (hires, ("keep", "VORBIS", False, 44100, 0), "mp3:320"),
            (hires, ("keep", "ALAC", False, 192000, 24), "keep"), (hires, ("flac:8", "MP3", False, 44100, 0), "keep"),
            (hires, ("flac:8", "MP3", True, 44100, 0), "flac:8"), (hires, ("mp3:192", "MP3", True, 44100, 0), "mp3:192"),
            ({}, ("keep", "FLAC", False, 44100, 16), "keep"), (None, ("keep", "OPUS", False, 48000, 0), "keep")):
        check(tc.resolve(*args, can) == want, f"{args} → {want} (got {tc.resolve(*args, can)})")
    check(tc.resolve("keep", "DSF", False, 2822400, 1, walkman, "aac:256") == "aac:256", "an unplayable file follows the DAP's default")
    check(tc.resolve("keep", "OPUS", False, 48000, 0, walkman, "flac:8") == "mp3:320", "a lossy file does not become lossless on its own")
    check(tc.playable(tc.store_playable(hires)) == hires and tc.store_playable(tc.everything()) == "", "playable round trip")
    # --- WAV that carries its tags in INFO only
    for enc in ("utf-8", "cp932"):
        p = tone(f"info-{enc}.wav", 44100, "-bitexact")
        body = b"INFO"
        for cid, v in ((b"INAM", "夜明け前"), (b"IART", "みずの"), (b"IPRD", "百年の灯"), (b"ITRK", "4"), (b"ISFT", "x")):
            v = v.encode(enc) + b"\0"
            body += struct.pack("<4sI", cid, len(v)) + v + b"\0" * (len(v) & 1)
        raw = p.read_bytes() + struct.pack("<4sI", b"LIST", len(body)) + body
        p.write_bytes(raw[:4] + struct.pack("<I", len(raw) - 8) + raw[8:])
        r = tags.read(p)
        check((r["title"], r["artist"], r["album"], r["track"]) == ("夜明け前", "みずの", "百年の灯", 4), f"INFO in {enc} is read")
        for title in ("新しい題", "もっともっと長い新しい題", "短"):
            tags.write(p, {**r, "title": title}, JPEG, 9)
            check(tags.read(p)["title"] == title and tagmap.get_info(p)["TITLE"] == [title], f"INFO in {enc} follows an edit")
            check(all_of(p)["ALBUM"] == ["百年の灯"], "INFO keeps the rest")
            check(struct.unpack("<I", p.read_bytes()[4:8])[0] == p.stat().st_size - 8, "the RIFF size is right")
        subprocess.run(["ffmpeg", "-v", "error", "-xerror", "-i", str(p), "-map", "0:a", "-f", "null", "-"], check=True)
        check(abs(tags.read(p)["duration"] - 1) < 0.01, "the audio is untouched")
    # --- an old database: one limit for everything becomes a limit per format, once
    db.init()
    with db.tx() as con:
        con.execute("INSERT INTO devices (id, created_at, max_rate, max_bits) VALUES ('d', 0, 48000, 16)")
        con.execute("ALTER TABLE devices DROP COLUMN playable")
        con.execute("ALTER TABLE tracks DROP COLUMN gain")
        con.execute("INSERT INTO albums (id, device_id, key, added_at, updated_at) VALUES ('a', 'd', 'k', 0, 0)")
        con.execute("INSERT INTO tracks (id, device_id, album_id, path, codec, mtime) VALUES ('t', 'd', 'a', 'x.wav', 'WAV', 5), ('u', 'd', 'a', 'x.mp3', 'MP3', 5)")
    db.init()
    can = tc.playable(db.one("SELECT playable FROM devices")["playable"])
    check(can["flac"] == {"rate": 48000, "bits": 16} and can["dsd"]["rate"] == 0, "limits are migrated")
    check([r["mtime"] for r in db.q("SELECT mtime FROM tracks ORDER BY id")] == [0, 0], "files are read again after the upgrade")
    print(f"ok    formats and tags: {n_ok} checks")


if __name__ == "__main__":
    try:
        main()
    finally:
        import shutil
        shutil.rmtree(WORK, ignore_errors=True)
