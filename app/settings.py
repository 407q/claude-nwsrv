"""Application settings stored in the database, with environment defaults."""
import json

from . import db
from .config import MB_CONTACT, OFFLINE

DEFAULTS = {
    "theme": "auto",                 # auto | light | dark
    "online": not OFFLINE,           # MusicBrainz / Cover Art Archive / iTunes lookups
    "mb_contact": MB_CONTACT,        # sent to MusicBrainz in the User-Agent
    "cd_eject": True,                # eject the disc after ripping
    "flac_level": 8,                 # FLAC compression level 0-8 (lossless either way)
    "default_root": "Music",
    "default_template": "{albumartist}/{album}/{discprefix}{track:02} {title}",
    "default_playlist_dir": "Playlists",
    "measure": True,                 # measure the loudness of what comes into the tray (ReplayGain tags)
    "compilation_label": "various",  # various ("Various Artists") | names ("A、B、他3名")
    "backup_interval": "weekly",     # off | daily | weekly (only when something changed)
    "backup_keep": 3,                # automatic backups to keep; ones made by hand stay
    "backup_music": True,            # include the music of the mounted DAPs
    "backup_art": False,             # include the artwork cache
    "backup_level": "normal",        # fast | normal | max (zstd 3 / 9 / 19)
}


def get_all() -> dict:
    out = dict(DEFAULTS)
    for r in db.q("SELECT key, value FROM settings"):
        if r["key"] in DEFAULTS:
            out[r["key"]] = json.loads(r["value"])
    return out


def get(key):
    return get_all()[key]


def update(values: dict) -> dict:
    for k, v in values.items():
        if k not in DEFAULTS:
            continue
        if k == "flac_level":
            v = max(0, min(8, int(v)))
        elif k == "backup_keep":
            v = max(1, min(100, int(v)))
        elif k == "backup_interval" and v not in ("off", "daily", "weekly"):
            continue
        elif k == "backup_level" and v not in ("fast", "normal", "max"):
            continue
        elif isinstance(DEFAULTS[k], bool):
            v = bool(v)
        else:
            v = str(v)
        db.x("INSERT INTO settings (key, value) VALUES (?, ?) ON CONFLICT(key) DO UPDATE SET value = excluded.value",
             (k, json.dumps(v)))
    return get_all()
