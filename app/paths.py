"""Where a track lives on a DAP, rendered from the device's path template."""
import posixpath
import re

_ILLEGAL = re.compile(r'[\x00-\x1f<>:"/\\|?*]')
TOKENS = ("albumartist", "album", "artist", "title", "year", "genre", "disc",
          "disctotal", "track", "discprefix")


def safe_segment(s: str, limit=120) -> str:
    s = _ILLEGAL.sub("_", str(s)).strip().rstrip(". ")
    return s[:limit].rstrip(". ") or "_"


class _Fmt(dict):
    def __missing__(self, key):
        return ""


def render(device: dict, album: dict, track: dict, ext: str, disctotal: int) -> str:
    """Relative POSIX path of one track on the device."""
    vals = _Fmt(
        albumartist=safe_segment(album.get("albumartist") or track.get("artist") or "Unknown Artist"),
        artist=safe_segment(track.get("artist") or album.get("albumartist") or "Unknown Artist"),
        album=safe_segment(album.get("title") or "Unknown Album"),
        title=safe_segment(track.get("title") or f"Track {track.get('track', 0)}"),
        year=album.get("year") or "", genre=safe_segment(album["genre"]) if album.get("genre") else "",
        disc=track.get("disc") or 1, disctotal=disctotal, track=track.get("track") or 0,
        discprefix=f"{track.get('disc') or 1}-" if disctotal > 1 else "",
    )
    try:
        rendered = (device.get("path_template") or "{title}").format_map(vals)
    except (ValueError, KeyError, IndexError, AttributeError):
        rendered = "{album}/{track:02} {title}".format_map(vals)
    root = [safe_segment(p) for p in (device.get("music_root") or "").split("/") if p.strip()]
    parts = [safe_segment(p) for p in rendered.split("/") if p.strip()]
    return "/".join(root + parts) + f".{ext}"


def unique(rel: str, taken) -> str:
    """Add ' (2)', ' (3)' … until `taken(rel)` is False."""
    if not taken(rel):
        return rel
    stem, ext = posixpath.splitext(rel)
    n = 2
    while taken(f"{stem} ({n}){ext}"):
        n += 1
    return f"{stem} ({n}){ext}"
