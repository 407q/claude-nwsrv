"""Tags in every container, seen through one set of names.

FLAC and Ogg (Vorbis comments), ID3 (MP3, WAV, AIFF, DSF, DFF), MP4 and APEv2
all name the same things differently. Here every tag has one name, the Vorbis
one in capitals (TITLE, ALBUMARTIST, REPLAYGAIN_TRACK_GAIN, ...), so a file can
be converted into another container without losing what it carried. Names with
no counterpart go to the container's free-form tags (TXXX, "----").

Not carried: binary blobs (PRIV, GEOB), synchronised lyrics (SYLT), and picture
types other than the cover in MP4, which has no place for them.
"""
import base64
import re
import struct

from mutagen.apev2 import APEv2, APEValue, BINARY, TEXT
from mutagen.flac import FLAC, Picture
from mutagen.id3 import APIC, COMM, ID3, POPM, TXXX, UFID, USLT, Frames, TextFrame, UrlFrame
from mutagen.mp4 import AtomDataType, MP4Cover, MP4FreeForm, MP4Tags

FRONT, OTHER = 3, 0      # picture types that show as "the cover"

ID3_NAMES = {
    "TIT2": "TITLE", "TPE1": "ARTIST", "TALB": "ALBUM", "TPE2": "ALBUMARTIST", "TDRC": "DATE",
    "TCON": "GENRE", "TCOM": "COMPOSER", "TBPM": "BPM", "TCMP": "COMPILATION", "TCOP": "COPYRIGHT",
    "TENC": "ENCODEDBY", "TEXT": "LYRICIST", "TMED": "MEDIA", "TMOO": "MOOD", "TIT1": "GROUPING",
    "TIT3": "SUBTITLE", "TPE3": "CONDUCTOR", "TPE4": "REMIXER", "TPUB": "LABEL", "TSO2": "ALBUMARTISTSORT",
    "TSOA": "ALBUMSORT", "TSOC": "COMPOSERSORT", "TSOP": "ARTISTSORT", "TSOT": "TITLESORT",
    "TSRC": "ISRC", "TSST": "DISCSUBTITLE", "TLAN": "LANGUAGE", "TDOR": "ORIGINALDATE",
    "TKEY": "INITIALKEY", "TOPE": "ORIGINALARTIST", "TOAL": "ORIGINALALBUM",
}
MP4_NAMES = {
    "\xa9nam": "TITLE", "\xa9ART": "ARTIST", "\xa9alb": "ALBUM", "aART": "ALBUMARTIST", "\xa9day": "DATE",
    "\xa9gen": "GENRE", "\xa9wrt": "COMPOSER", "\xa9cmt": "COMMENT", "\xa9lyr": "LYRICS", "\xa9grp": "GROUPING",
    "cprt": "COPYRIGHT", "desc": "DESCRIPTION", "soal": "ALBUMSORT", "soar": "ARTISTSORT",
    "soaa": "ALBUMARTISTSORT", "sonm": "TITLESORT", "soco": "COMPOSERSORT", "tmpo": "BPM", "cpil": "COMPILATION",
    "\xa9wrk": "WORK", "\xa9mvn": "MOVEMENTNAME",
}
APE_NAMES = {"ALBUM ARTIST": "ALBUMARTIST", "YEAR": "DATE"}
INFO_NAMES = {"INAM": "TITLE", "IART": "ARTIST", "IPRD": "ALBUM", "ICRD": "DATE", "IGNR": "GENRE",
              "ICMT": "COMMENT", "ICOP": "COPYRIGHT", "IMUS": "COMPOSER", "ITRK": "TRACKNUMBER", "IPRT": "TRACKNUMBER"}
_ID3_BY_NAME = {v: k for k, v in ID3_NAMES.items()}
_MP4_BY_NAME = {v: k for k, v in MP4_NAMES.items()}
_APE_BY_NAME = {"ALBUMARTIST": "Album Artist", "DATE": "Year"}
MP4_FREE = "----:com.apple.iTunes:"
MB_UFID = "http://musicbrainz.org"

# About the old stream, not about the music: wrong once it is encoded again.
STREAM = re.compile(r"^(ENCODER|ENCODER.?SETTINGS|ENCODING.?PARAMS|ITUNSMPB|ITUNNORM|ITUNPGAP|TSSE|TLEN|TSIZ|LENGTH|"
                    r"WAVEFORMATEXTENSIBLE_CHANNEL_MASK|ACCURATERIP.*)$")
# Only true while the samples are the same.
EXACT = {"MQAENCODER", "ORIGINALSAMPLERATE"}


def _pair(s: str) -> tuple[str, str]:
    n, _, total = str(s).partition("/")
    return n.strip(), total.strip()


def _add(out: dict, name: str, values):
    vals = [str(v).strip("\x00") for v in values if str(v).strip("\x00").strip()]
    if vals:
        out.setdefault(name, []).extend(vals)


def _split_numbers(out: dict) -> dict:
    for num, total in (("TRACKNUMBER", "TRACKTOTAL"), ("DISCNUMBER", "DISCTOTAL")):
        if out.get(num) and "/" in out[num][0]:
            n, t = _pair(out[num][0])
            out[num] = [n]
            if t:
                out.setdefault(total, [t])
    return out


# ---------------------------------------------------------------- reading

def get(tags) -> dict[str, list[str]]:
    """Every text tag of a mutagen tag object, under the common names."""
    out: dict[str, list[str]] = {}
    if tags is None:
        return out
    if isinstance(tags, ID3):
        _get_id3(tags, out)
    elif isinstance(tags, MP4Tags):
        _get_mp4(tags, out)
    elif isinstance(tags, APEv2):
        for k, v in tags.items():
            if v.kind == TEXT:
                name = {"TRACK": "TRACKNUMBER", "DISC": "DISCNUMBER"}.get(k.upper(), APE_NAMES.get(k.upper(), k.upper()))
                _add(out, name, list(v))
    else:                                  # Vorbis comments
        for k, v in tags:
            if k.upper() not in ("METADATA_BLOCK_PICTURE", "COVERART", "COVERARTMIME"):
                _add(out, k.upper(), [v])
    return _split_numbers(out)


def _get_id3(tags: ID3, out: dict):
    for f in tags.values():
        fid = f.FrameID
        if fid == "TXXX":
            _add(out, f.desc.upper(), f.text)
        elif fid == "TCON":
            _add(out, "GENRE", f.genres)
        elif fid in ("TRCK", "TPOS"):
            _add(out, "TRACKNUMBER" if fid == "TRCK" else "DISCNUMBER", f.text[:1])
        elif fid == "COMM":
            _add(out, f.desc.upper() if f.desc.lower().startswith("itun") else "COMMENT", f.text)
        elif fid == "USLT":
            _add(out, "LYRICS", [f.text])
        elif fid == "UFID" and f.owner == MB_UFID:
            _add(out, "MUSICBRAINZ_TRACKID", [f.data.decode("ascii", "replace")])
        elif fid == "POPM":
            _add(out, "RATING", [round(f.rating / 2.55)] if f.rating else [])
        elif fid == "RVA2" and f.channel == 1 and f.desc.lower() in ("track", "album"):
            key = f"REPLAYGAIN_{f.desc.upper()}"
            out.setdefault(f"{key}_GAIN", [f"{f.gain:+.2f} dB"])
            if f.peak:
                out.setdefault(f"{key}_PEAK", [f"{f.peak:.6f}"])
        elif fid in ("TMCL", "TIPL"):
            for role, who in f.people:
                if fid == "TMCL":
                    _add(out, "PERFORMER", [f"{who} ({role})" if role else who])
                else:
                    _add(out, {"MIX": "MIXER", "DJ-MIX": "DJMIXER"}.get(role.upper(), role.upper() or "PERFORMER"), [who])
        elif isinstance(f, TextFrame):
            _add(out, ID3_NAMES.get(fid, fid), f.text)
        elif isinstance(f, UrlFrame):
            _add(out, f"{getattr(f, 'desc', '')}".upper() or fid, [f.url])


def _get_mp4(tags: MP4Tags, out: dict):
    for k, v in tags.items():
        if k in ("trkn", "disk"):
            n, t = (v[0] if v else (0, 0))
            base = "TRACK" if k == "trkn" else "DISC"
            _add(out, f"{base}NUMBER", [n] if n else [])
            _add(out, f"{base}TOTAL", [t] if t else [])
        elif k == "cpil":
            _add(out, "COMPILATION", ["1"] if v else [])
        elif k.startswith("----:"):
            for x in v:
                if getattr(x, "dataformat", AtomDataType.UTF8) in (AtomDataType.UTF8, AtomDataType.IMPLICIT):
                    try:
                        _add(out, k.rsplit(":", 1)[1].upper(), [bytes(x).decode("utf-8")])
                    except UnicodeDecodeError:
                        pass
        elif k in MP4_NAMES:
            _add(out, MP4_NAMES[k], v if isinstance(v, list) else [v])


# ---------------------------------------------------------------- writing

def put(tags, new: dict[str, list[str]]):
    """Set the named tags; an empty list removes one. Everything else stays."""
    new = dict(new)
    if isinstance(tags, (ID3, MP4Tags, APEv2)):
        # These keep "3/12" in one place: bring the other half along.
        have = get(tags)
        for base in ("TRACK", "DISC"):
            if f"{base}NUMBER" in new or f"{base}TOTAL" in new:
                n, t = (((new[k] if k in new else have.get(k)) or [""])[0] for k in (f"{base}NUMBER", f"{base}TOTAL"))
                new.pop(f"{base}TOTAL", None)
                new[f"{base}NUMBER"] = [f"{n}/{t}" if t else n] if n else []
    for name, vals in new.items():
        if isinstance(tags, ID3):
            _put_id3(tags, name, vals)
        elif isinstance(tags, MP4Tags):
            _put_mp4(tags, name, vals)
        elif isinstance(tags, APEv2):
            key = {"TRACKNUMBER": "Track", "DISCNUMBER": "Disc"}.get(name, _APE_BY_NAME.get(name, name))
            if vals:
                tags[key] = vals
            elif key in tags:
                del tags[key]
        elif vals:
            tags[name] = vals
        elif name in tags:
            del tags[name]


def _put_id3(tags: ID3, name: str, vals: list[str]):
    fid = {"TRACKNUMBER": "TRCK", "DISCNUMBER": "TPOS"}.get(name) or _ID3_BY_NAME.get(name)
    if not fid and re.match(r"^[TW][A-Z0-9]{3}$", name) and name in Frames:
        fid = name                       # a frame that came from ID3 under its own name
    if fid:
        tags.delall(fid)
        if vals:
            tags.add(Frames[fid](encoding=3, text=vals) if fid[0] == "T" else Frames[fid](url=vals[0]))
    elif name == "COMMENT":
        for k in [k for k, f in tags.items() if f.FrameID == "COMM" and not f.desc.lower().startswith("itun")]:
            del tags[k]
        if vals:
            tags.add(COMM(encoding=3, lang="eng", desc="", text=["\n".join(vals)]))
    elif name == "LYRICS":
        tags.delall("USLT")
        if vals:
            tags.add(USLT(encoding=3, lang="und", desc="", text="\n".join(vals)))
    elif name == "MUSICBRAINZ_TRACKID":
        tags.delall(f"UFID:{MB_UFID}")
        if vals:
            tags.add(UFID(owner=MB_UFID, data=vals[0].encode("ascii", "replace")))
    elif name == "RATING" and (not vals or vals[0].isdigit()):
        tags.delall("POPM")
        if vals:
            tags.add(POPM(email="", rating=min(255, round(int(vals[0]) * 2.55)), count=0))
    else:
        for k in [k for k, f in tags.items() if f.FrameID == "TXXX" and f.desc.upper() == name]:
            del tags[k]
        if vals:
            tags.add(TXXX(encoding=3, desc=name, text=vals))


def _put_mp4(tags: MP4Tags, name: str, vals: list[str]):
    if name in ("TRACKNUMBER", "DISCNUMBER"):
        n, t = _pair(vals[0]) if vals else ("", "")
        tags["trkn" if name == "TRACKNUMBER" else "disk"] = [tuple(min(65535, int(x)) if x.isdigit() else 0 for x in (n, t))]
        return
    atom = _MP4_BY_NAME.get(name)
    if atom == "tmpo":
        try:
            vals = [round(float(v)) for v in vals[:1]]
        except ValueError:
            atom = None                  # not a number: keep it as free-form text
    if atom == "cpil":
        vals = vals and vals[0].strip().lower() not in ("0", "false", "no")
    if atom:
        if vals:
            tags[atom] = vals
        else:
            tags.pop(atom, None)
        return
    for k in [k for k in tags if k.startswith("----:") and k.rsplit(":", 1)[1].upper() == name]:
        del tags[k]
    if vals:
        # ReplayGain is lower case in MP4 by convention, and some players look for exactly that.
        key = MP4_FREE + (name.lower() if name.startswith("REPLAYGAIN_") else name)
        tags[key] = [MP4FreeForm(v.encode(), AtomDataType.UTF8) for v in vals]


# ---------------------------------------------------------------- pictures

def pictures(f, tags) -> list[tuple[int, str, str, bytes]]:
    """(type, mime, description, data) of every embedded picture."""
    if isinstance(f, FLAC):
        return [(p.type, p.mime, p.desc, p.data) for p in f.pictures]
    if isinstance(tags, ID3):
        return [(int(p.type), p.mime, p.desc, p.data) for p in tags.getall("APIC")]
    if isinstance(tags, MP4Tags):
        return [(FRONT if i == 0 else OTHER, "image/png" if c.imageformat == MP4Cover.FORMAT_PNG else "image/jpeg", "", bytes(c))
                for i, c in enumerate(tags.get("covr") or [])]
    if isinstance(tags, APEv2):
        return [(FRONT if "front" in k.lower() else 4, "", "", v.value.split(b"\0", 1)[-1])
                for k, v in tags.items() if k.lower().startswith("cover art") and v.kind == BINARY]
    out = []
    if tags is not None:
        for b64 in tags.get("metadata_block_picture", []):
            try:
                p = Picture(base64.b64decode(b64))
                out.append((p.type, p.mime, p.desc, p.data))
            except Exception:
                pass
    return out


def split_cover(pics: list) -> tuple[bytes | None, list]:
    """The picture shown as the cover, and the rest (back cover, booklet, ...)."""
    i = next((i for want in (FRONT, OTHER) for i, p in enumerate(pics) if p[0] == want), None)
    if i is None:
        return None, pics
    return pics[i][3], pics[:i] + pics[i + 1:]


def set_pictures(f, tags, cover: bytes | None, rest: list):
    """The cover (JPEG) first, then the other pictures as they were."""
    pics = ([(FRONT, "image/jpeg", "", cover)] if cover else []) + list(rest)
    if isinstance(tags, ID3):
        tags.delall("APIC")
        for n, (typ, mime, desc, data) in enumerate(pics):
            # ID3 tells pictures apart by description only: two empty ones would overwrite each other.
            desc = "Cover" if cover and n == 0 else desc or f"{typ}-{n}"
            while tags.getall(f"APIC:{desc}"):
                desc += "'"
            tags.add(APIC(encoding=3, mime=mime, type=typ, desc=desc, data=data))
    elif isinstance(tags, MP4Tags):
        keep = pics if cover else [p for p in pics if p[0] in (FRONT, OTHER)]
        keep = [p for p in keep if p[0] in (FRONT, OTHER)]      # no types here: a back cover would pass for the cover
        if keep:
            tags["covr"] = [MP4Cover(p[3], imageformat=MP4Cover.FORMAT_PNG if p[3][:4] == b"\x89PNG" else MP4Cover.FORMAT_JPEG)
                            for p in keep]
        else:
            tags.pop("covr", None)
    elif isinstance(tags, APEv2):
        for k in [k for k in tags.keys() if k.lower() == "cover art (front)"]:
            del tags[k]
        if cover:
            tags["Cover Art (Front)"] = APEValue(b"cover.jpg\0" + cover, BINARY)
    else:
        blocks = []
        for typ, mime, desc, data in pics:
            p = Picture()
            p.type, p.mime, p.desc, p.data = typ, mime or "image/jpeg", desc, data
            blocks.append(p)
        if isinstance(f, FLAC):
            f.clear_pictures()
            for p in blocks:
                f.add_picture(p)
        elif blocks:
            tags["metadata_block_picture"] = [base64.b64encode(p.write()).decode() for p in blocks]
        elif "metadata_block_picture" in tags:
            del tags["metadata_block_picture"]


# ---------------------------------------------------------------- converting

_GAIN = re.compile(r"\s*([+-]?\d+(?:\.\d+)?)")


def gain(tags: dict, what: str) -> float | None:
    """The ReplayGain value (dB, against -18 LUFS) a file carries for its track or album."""
    m = _GAIN.match((tags.get(f"REPLAYGAIN_{what}_GAIN") or [""])[0])
    if m:
        return float(m[1])
    try:
        return round(int(tags[f"R128_{what}_GAIN"][0]) / 256 + 5, 2)
    except (KeyError, ValueError):
        return None


def _r128(db: float) -> str:
    # Opus has its own gain tags, against -23 LUFS instead of -18 and in 1/256 dB (RFC 7845).
    return str(max(-32768, min(32767, round((db - 5) * 256))))


def gain_tags(track: float, peak: float, album: float, album_peak: float, opus=False) -> dict:
    rg = {"REPLAYGAIN_TRACK_GAIN": [f"{track:+.2f} dB"], "REPLAYGAIN_TRACK_PEAK": [f"{peak:.6f}"],
          "REPLAYGAIN_ALBUM_GAIN": [f"{album:+.2f} dB"], "REPLAYGAIN_ALBUM_PEAK": [f"{album_peak:.6f}"]}
    if opus:
        return {**{k: [] for k in rg}, "R128_TRACK_GAIN": [_r128(track)], "R128_ALBUM_GAIN": [_r128(album)]}
    return rg


def for_conversion(src: dict, *, exact: bool, from_opus: bool, to_opus: bool) -> dict:
    """What a file's tags should be after encoding it into another file."""
    out = {k: v for k, v in src.items() if not STREAM.match(k) and (exact or k not in EXACT)}
    for what in ("TRACK", "ALBUM"):
        rg, r128 = f"REPLAYGAIN_{what}_GAIN", f"R128_{what}_GAIN"
        if to_opus and not from_opus:
            m = _GAIN.match((out.pop(rg, None) or [""])[0])
            out.pop(f"REPLAYGAIN_{what}_PEAK", None)
            if m:
                out[r128] = [_r128(float(m[1]))]
        elif from_opus and not to_opus:
            try:
                out.setdefault(rg, [f"{int(out.pop(r128)[0]) / 256 + 5:+.2f} dB"])
            except (KeyError, ValueError):
                pass
    return out


# ---------------------------------------------------------------- RIFF INFO (WAV)
# Many WAV files carry their tags in a LIST/INFO chunk only, which mutagen does not read.

def _info_chunks(fh):
    """(offset of the chunk, its size, is it the last one) for each LIST/INFO chunk."""
    fh.seek(0, 2)
    end = fh.tell()
    fh.seek(0)
    head = fh.read(12)
    if head[:4] != b"RIFF" or head[8:12] != b"WAVE":
        return
    pos = 12
    while pos + 8 <= end:
        fh.seek(pos)
        cid, size = struct.unpack("<4sI", fh.read(8))
        nxt = pos + 8 + size + (size & 1)
        if cid == b"LIST" and fh.read(4) == b"INFO":
            yield pos, size, nxt >= end
        pos = nxt


def _info_fields(fh, pos: int, size: int) -> list[tuple[str, bytes]]:
    fh.seek(pos + 12)
    data, out, i = fh.read(max(0, size - 4)), [], 0
    while i + 8 <= len(data):
        cid, n = struct.unpack("<4sI", data[i:i + 8])
        out.append((cid.decode("latin-1"), data[i + 8:i + 8 + n].rstrip(b"\0")))
        i += 8 + n + (n & 1)
    return out


def _info_encoding(fields) -> str:
    for enc in ("utf-8", "cp932"):
        try:
            for _, v in fields:
                v.decode(enc)
            return enc
        except UnicodeDecodeError:
            continue
    return "latin-1"


def get_info(path) -> dict[str, list[str]]:
    out: dict[str, list[str]] = {}
    try:
        with open(path, "rb") as fh:
            for pos, size, _ in list(_info_chunks(fh)):
                fields = _info_fields(fh, pos, size)
                enc = _info_encoding(fields)
                for cid, v in fields:
                    name = INFO_NAMES.get(cid)
                    if name and name not in out:
                        _add(out, name, [v.decode(enc)])
    except OSError:
        pass
    return _split_numbers(out)


def sync_info(path, now: dict[str, list[str]]):
    """Bring an existing INFO chunk in line with the tags just written, so a
    player that reads INFO does not show the old ones. Files without one stay without."""
    with open(path, "r+b") as fh:
        chunks = list(_info_chunks(fh))
        if not chunks:
            return
        pos, size, last = chunks[-1]
        old = _info_fields(fh, pos, size)
        enc = _info_encoding(old)
        fields = []
        for cid, v in old:
            name = INFO_NAMES.get(cid)
            if name:
                v = (now.get(name) or [""])[0].encode(enc, "replace")
            if v:
                fields.append((cid, v))
        have = {INFO_NAMES.get(c) for c, _ in fields}
        for cid, name in INFO_NAMES.items():
            if cid not in ("IPRT",) and name not in have and now.get(name):
                fields.append((cid, now[name][0].encode(enc, "replace")))
        if fields == old:
            return
        body = b"INFO"
        for cid, v in fields:
            v += b"\0"
            body += struct.pack("<4sI", cid.encode("latin-1"), len(v)) + v + b"\0" * (len(v) & 1)
        if last:
            fh.seek(pos)
            fh.truncate()
        else:
            fh.seek(pos)
            fh.write(b"JUNK")            # readers skip it; the audio does not have to move
            fh.seek(0, 2)
            if fh.tell() & 1:
                fh.write(b"\0")
        fh.write(struct.pack("<4sI", b"LIST", len(body)) + body)
        end = fh.tell()
        fh.seek(4)
        fh.write(struct.pack("<I", min(end - 8, 0xFFFFFFFF)))
