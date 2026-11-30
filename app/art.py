"""Content-addressed artwork cache.

Every image is normalised to a baseline JPEG (max 1000px, what gets embedded
and written as cover.jpg on the DAP) plus a 480px thumbnail, and stored under
its hash. The same picture on two DAPs is stored once, and the UI can show a
disconnected DAP's covers from here.
"""
import hashlib
import io
from pathlib import Path

from PIL import Image

from .config import ART_DIR

COVER_MAX = 1000
THUMB_MAX = 480


def _normalise(data: bytes) -> Image.Image:
    img = Image.open(io.BytesIO(data))
    img.load()
    if img.mode not in ("RGB", "L"):
        bg = Image.new("RGB", img.size, (255, 255, 255))
        rgba = img.convert("RGBA")
        bg.paste(rgba, mask=rgba.split()[-1])
        img = bg
    return img.convert("RGB")


def path(key: str, kind="cover") -> Path:
    return ART_DIR / key[:2] / (f"{key}.jpg" if kind == "cover" else f"{key}-t.jpg")


def put(data: bytes) -> str:
    """Store an image, return its key. Raises on unreadable data.

    The key is the hash of the *normalised* cover. That is exactly what gets
    embedded into files and written as cover.jpg, so reading it back from a
    DAP yields the same key: the same picture is recognised as the same."""
    key = hashlib.sha1(data).hexdigest()[:20]
    if path(key).exists():
        return key
    img = _normalise(data)
    c = img.copy()
    c.thumbnail((COVER_MAX, COVER_MAX), Image.LANCZOS)
    buf = io.BytesIO()
    # Baseline (non-progressive) JPEG: some DAP firmwares cannot decode progressive.
    c.save(buf, "JPEG", quality=90, progressive=False, optimize=True)
    cover = buf.getvalue()
    key = hashlib.sha1(cover).hexdigest()[:20]
    if path(key).exists():
        return key
    path(key).parent.mkdir(parents=True, exist_ok=True)
    path(key).write_bytes(cover)
    t = img.copy()
    t.thumbnail((THUMB_MAX, THUMB_MAX), Image.LANCZOS)
    t.save(path(key, "thumb"), "JPEG", quality=85)
    return key


def put_safe(data: bytes | None) -> str:
    if not data:
        return ""
    try:
        return put(data)
    except Exception:
        return ""


def read(key: str) -> bytes | None:
    if not key:
        return None
    p = path(key)
    return p.read_bytes() if p.exists() else None


def restore(key: str, cover: bytes):
    """Put back a cover from a backup under its own key, and remake the thumbnail."""
    p = path(key)
    p.parent.mkdir(parents=True, exist_ok=True)
    p.write_bytes(cover)
    t = Image.open(io.BytesIO(cover)).convert("RGB")
    t.thumbnail((THUMB_MAX, THUMB_MAX), Image.LANCZOS)
    t.save(path(key, "thumb"), "JPEG", quality=85)
