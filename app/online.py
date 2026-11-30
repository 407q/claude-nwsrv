"""Online metadata: MusicBrainz (disc lookup, search), Cover Art Archive and the
iTunes Search API (which covers Japanese releases well)."""
import threading
import time
from urllib.parse import urlparse

import httpx

from . import settings

MB = "https://musicbrainz.org/ws/2"
CAA = "https://coverartarchive.org"
ART_HOSTS = ("coverartarchive.org", "archive.org", "mzstatic.com")

_mb_lock = threading.Lock()
_mb_last = 0.0


def _online():
    return settings.get("online")


def _client():
    contact = settings.get("mb_contact") or "self-hosted"
    return httpx.Client(headers={"User-Agent": f"DapDock/0.2 ( {contact} )", "Accept": "application/json"},
                        timeout=15, follow_redirects=True)


def _mb_get(path: str, params: dict):
    """MusicBrainz allows one request per second per client."""
    global _mb_last
    if not _online():
        return None
    with _mb_lock:
        wait = 1.1 - (time.time() - _mb_last)
        if wait > 0:
            time.sleep(wait)
        try:
            with _client() as c:
                r = c.get(f"{MB}/{path}", params={**params, "fmt": "json"})
        finally:
            _mb_last = time.time()
    if r.status_code == 404:
        return None
    r.raise_for_status()
    return r.json()


def _credit(ac) -> str:
    return "".join(c.get("name", "") + c.get("joinphrase", "") for c in ac or []).strip()


def lookup_disc(discid: str, toc: str, ntracks: int) -> list[dict]:
    """Candidate releases for a CD, best first. Each: title, artist, year,
    tracks[{title, artist}], release_id, art (url or '')."""
    try:
        data = _mb_get(f"discid/{discid}", {"toc": toc, "inc": "artist-credits recordings"})
    except Exception:
        return []
    if not data:
        return []
    releases = data.get("releases") or []
    out = []
    for rel in releases:
        media = rel.get("media") or []
        medium = next((m for m in media if any(d.get("id") == discid for d in m.get("discs") or [])), None)
        medium = medium or next((m for m in media if len(m.get("tracks") or []) == ntracks), None)
        if not medium:
            continue
        album_artist = _credit(rel.get("artist-credit"))
        tracks = []
        for t in medium.get("tracks") or []:
            a = _credit(t.get("artist-credit")) or _credit((t.get("recording") or {}).get("artist-credit"))
            tracks.append({"title": t.get("title") or (t.get("recording") or {}).get("title", ""),
                           "artist": "" if a == album_artist else a})
        caa = rel.get("cover-art-archive") or {}
        out.append({
            "release_id": rel["id"], "title": rel.get("title", ""), "artist": album_artist,
            "year": (rel.get("date") or "")[:4], "country": rel.get("country", ""),
            "disc": medium.get("position", 1), "discs": len(media), "tracks": tracks,
            "art": f"{CAA}/release/{rel['id']}/front-500" if caa.get("front") else "",
            "art_full": f"{CAA}/release/{rel['id']}/front-1200" if caa.get("front") else "",
            "exact": any(d.get("id") == discid for d in medium.get("discs") or []),
        })
    # Releases that actually carry art and an exact disc match are more useful first.
    out.sort(key=lambda r: (not r["exact"], not r["art"]))
    return out


def search_art(artist: str, album: str) -> list[dict]:
    """Artwork candidates: [{thumb, full, title, artist, year, source}]."""
    if not _online() or not (artist or album):
        return []
    out = []
    term = f"{artist} {album}".strip()
    try:
        with _client() as c:
            r = c.get("https://itunes.apple.com/search",
                      params={"term": term, "entity": "album", "limit": 12, "country": "JP"})
            for it in (r.json().get("results") or []) if r.status_code == 200 else []:
                u = it.get("artworkUrl100") or ""
                if not u:
                    continue
                out.append({"thumb": u.replace("100x100bb", "300x300bb"),
                            "full": u.replace("100x100bb", "1200x1200bb"),
                            "title": it.get("collectionName", ""), "artist": it.get("artistName", ""),
                            "year": (it.get("releaseDate") or "")[:4], "source": "itunes"})
    except Exception:
        pass
    q = []
    if album:
        q.append(f'releasegroup:"{album.replace(chr(34), "")}"')
    if artist:
        q.append(f'artist:"{artist.replace(chr(34), "")}"')
    try:
        data = _mb_get("release-group", {"query": " AND ".join(q), "limit": 12}) or {}
        for g in data.get("release-groups") or []:
            out.append({"thumb": f"{CAA}/release-group/{g['id']}/front-250",
                        "full": f"{CAA}/release-group/{g['id']}/front-1200",
                        "title": g.get("title", ""), "artist": _credit(g.get("artist-credit")),
                        "year": (g.get("first-release-date") or "")[:4], "source": "caa"})
    except Exception:
        pass
    return out


def fetch_image(url: str) -> bytes:
    host = urlparse(url).hostname or ""
    if not any(host == h or host.endswith("." + h) for h in ART_HOSTS):
        raise ValueError("host not allowed")
    with _client() as c:
        r = c.get(url)
        final = r.url.host or ""
        if not any(final == h or final.endswith("." + h) for h in ART_HOSTS):
            raise ValueError("redirected to a host that is not allowed")
        r.raise_for_status()
        if len(r.content) > 30 * 1024 * 1024:
            raise ValueError("image too large")
        return r.content
