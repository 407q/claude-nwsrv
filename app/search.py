"""Fuzzy search over one DAP's index.

No search index is stored. For each device the searchable text of every
track is normalised once and kept in memory (a few MB for tens of thousands
of tracks); it is rebuilt lazily the first time a query comes in after the
library changed. Matching uses RapidFuzz (C++): a query against 20 000
tracks takes about 15 ms, so the database does not grow at all.

Normalisation folds what people do not mean to distinguish when typing:
width and case (NFKC + casefold), Latin accents, katakana/hiragana, and
spacing around punctuation.
"""
import re
import threading
import unicodedata

from rapidfuzz import fuzz, process

from . import db, index

_lock = threading.Lock()
_cache: dict[str, tuple[int, dict]] = {}     # device_id -> (db.rev, data)

SEP = " \x1f "                               # between fields; never typed
_KATA = {c: c - 0x60 for c in range(0x30A1, 0x30F7)}   # ァ..ヶ -> ぁ..ゖ
_PUNCT = re.compile(r"[\s\-_.,:;!?'\"`~()\[\]{}<>/\\|・、。「」『』（）［］【】〜～♪☆★]+")


def norm(s: str) -> str:
    s = unicodedata.normalize("NFKC", s or "").casefold()
    # Strip Latin diacritics only (U+0300-036F). Japanese voiced marks are U+3099/309A and stay.
    s = unicodedata.normalize("NFD", s)
    s = "".join(c for c in s if not 0x300 <= ord(c) <= 0x36F)
    s = unicodedata.normalize("NFC", s).translate(_KATA)
    return _PUNCT.sub(" ", s).strip()


def _cutoff(term: str) -> float:
    """How close a term must come. Short terms must appear as typed, longer ones
    may carry a typo or two (one wrong letter in five scores 80)."""
    n = len(term)
    return 100 if n <= 3 else 75 if n <= 5 else 80


def _build(device_id: str) -> dict:
    tracks = db.q("""SELECT t.id, t.album_id, t.title, t.artist, t.composer, a.title AS album,
                     a.albumartist, a.genre, a.year
                     FROM tracks t JOIN albums a ON a.id = t.album_id WHERE t.device_id = ?""", (device_id,))
    album_text: dict[str, list[str]] = {}
    ids, album_of, full, titles = [], [], [], []
    for t in tracks:
        ids.append(t["id"])
        album_of.append(t["album_id"])
        title = norm(t["title"])
        titles.append(title)
        full.append(SEP.join((title, norm(t["artist"] or t["albumartist"]), norm(t["album"]),
                              norm(t["albumartist"]), norm(t["composer"]), norm(t["genre"]))))
        at = album_text.setdefault(t["album_id"], [norm(t["album"]), norm(t["albumartist"]), norm(t["genre"]), t["year"] or ""])
        if t["artist"]:
            at.extend(norm(a) for a in index.split_artists(t["artist"]))
    album_ids = list(album_text)
    albums = [SEP.join(dict.fromkeys(v)) for v in album_text.values()]
    album_titles = [album_text[a][0] for a in album_ids]
    return {"ids": ids, "album_of": album_of, "full": full, "titles": titles,
            "album_ids": album_ids, "albums": albums, "album_titles": album_titles}


def _data(device_id: str) -> dict:
    with _lock:
        hit = _cache.get(device_id)
        if hit and hit[0] == db.rev:
            return hit[1]
    data = _build(device_id)
    with _lock:
        _cache[device_id] = (db.rev, data)
    return data


def _rank(terms: list[str], choices: list[str], titles: list[str]) -> list[tuple[int, float]]:
    """Every term has to match somewhere (AND). Score: the mean of the terms'
    closeness, plus a little for matching the title and for exact matches."""
    scores: dict[int, float] | None = None
    for term in terms:
        hits = process.extract(term, choices, scorer=fuzz.partial_ratio, score_cutoff=_cutoff(term), limit=None)
        found = {i: s for _, s, i in hits}
        scores = found if scores is None else {i: scores[i] + found[i] for i in scores.keys() & found.keys()}
        if not scores:
            return []
    whole = " ".join(terms)
    out = []
    for i, s in scores.items():
        s /= len(terms)
        t = titles[i]
        if whole in t:
            s += 12 if t.startswith(whole) else 8
        elif fuzz.partial_ratio(whole, t) >= 85:
            s += 4
        if whole in choices[i]:
            s += 3
        out.append((i, s))
    out.sort(key=lambda x: -x[1])
    return out


def search(device_id: str, q: str, limit: int = 2000) -> dict:
    terms = [t for t in norm(q).split(" ") if t]
    if not terms:
        return {"tracks": [], "albums": []}
    d = _data(device_id)
    tracks = _rank(terms, d["full"], d["titles"])[:limit]
    albums = _rank(terms, d["albums"], d["album_titles"])
    # An album also counts when one of its tracks matches (a song title finds its album).
    seen = {d["album_ids"][i] for i, _ in albums}
    extra = []
    for i, _ in tracks:
        aid = d["album_of"][i]
        if aid not in seen:
            seen.add(aid)
            extra.append(aid)
    return {"tracks": [d["ids"][i] for i, _ in tracks],
            "albums": [d["album_ids"][i] for i, _ in albums] + extra}
