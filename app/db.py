"""SQLite access. One short-lived connection per call, serialised by a lock.

`rev` counts every mutation so the UI can watch one number and refetch only
when something changed. `on_change` (set by main) hears every bump.
"""
import sqlite3
import threading
import time
import uuid
from contextlib import contextmanager

from .config import DB_PATH

SCHEMA_VERSION = 3
_lock = threading.RLock()
rev = 0
on_change = None


def _changed():
    if on_change:
        on_change()

SCHEMA = """
CREATE TABLE IF NOT EXISTS settings (key TEXT PRIMARY KEY, value TEXT NOT NULL);
CREATE TABLE IF NOT EXISTS devices (
  id TEXT PRIMARY KEY,
  fs_uuid TEXT, usb_serial TEXT,
  nickname TEXT NOT NULL DEFAULT '', vendor TEXT NOT NULL DEFAULT '',
  model TEXT NOT NULL DEFAULT '', usb_id TEXT NOT NULL DEFAULT '',
  color INTEGER NOT NULL DEFAULT 0,
  music_root TEXT NOT NULL DEFAULT 'Music',
  path_template TEXT NOT NULL DEFAULT '{albumartist}/{album}/{discprefix}{track:02} {title}',
  playlist_dir TEXT NOT NULL DEFAULT 'Playlists',
  playlist_sep TEXT NOT NULL DEFAULT '/',
  playlist_ext TEXT NOT NULL DEFAULT 'm3u8',
  playlist_enc TEXT NOT NULL DEFAULT 'utf-8',
  playlist_paths TEXT NOT NULL DEFAULT 'relative',
  default_format TEXT NOT NULL DEFAULT 'keep',
  convert_uploads INTEGER NOT NULL DEFAULT 0,
  max_rate INTEGER NOT NULL DEFAULT 0,      -- no longer used: see playable
  max_bits INTEGER NOT NULL DEFAULT 0,
  playable TEXT NOT NULL DEFAULT '',        -- what it plays, per format (transcode.py); '' = everything
  backup_music INTEGER NOT NULL DEFAULT 1,  -- its music goes into backups
  automount INTEGER NOT NULL DEFAULT 1,
  created_at REAL NOT NULL, last_seen REAL, scanned_at REAL,
  usage_total INTEGER NOT NULL DEFAULT 0, usage_used INTEGER NOT NULL DEFAULT 0
);
-- Index of what is on each DAP. Rebuilt from the files by a scan.
CREATE TABLE IF NOT EXISTS albums (
  id TEXT PRIMARY KEY,
  device_id TEXT NOT NULL REFERENCES devices(id) ON DELETE CASCADE,
  key TEXT NOT NULL,
  title TEXT NOT NULL DEFAULT '', albumartist TEXT NOT NULL DEFAULT '',
  year TEXT NOT NULL DEFAULT '', genre TEXT NOT NULL DEFAULT '',
  art TEXT NOT NULL DEFAULT '',
  added_at REAL NOT NULL, updated_at REAL NOT NULL,
  UNIQUE (device_id, key)
);
CREATE TABLE IF NOT EXISTS tracks (
  id TEXT PRIMARY KEY,
  device_id TEXT NOT NULL REFERENCES devices(id) ON DELETE CASCADE,
  album_id TEXT NOT NULL REFERENCES albums(id) ON DELETE CASCADE,
  path TEXT NOT NULL,
  disc INTEGER NOT NULL DEFAULT 1, track INTEGER NOT NULL DEFAULT 0,
  title TEXT NOT NULL DEFAULT '', artist TEXT NOT NULL DEFAULT '',
  composer TEXT NOT NULL DEFAULT '',
  duration REAL NOT NULL DEFAULT 0, codec TEXT NOT NULL DEFAULT '',
  sample_rate INTEGER NOT NULL DEFAULT 0, bits INTEGER NOT NULL DEFAULT 0,
  channels INTEGER NOT NULL DEFAULT 0, bitrate INTEGER NOT NULL DEFAULT 0,
  size INTEGER NOT NULL DEFAULT 0, mtime REAL NOT NULL DEFAULT 0,
  art TEXT NOT NULL DEFAULT '',
  gain REAL, album_gain REAL,               -- ReplayGain in dB; NULL = not measured
  UNIQUE (device_id, path)
);
CREATE TABLE IF NOT EXISTS playlists (
  id TEXT PRIMARY KEY,
  device_id TEXT NOT NULL REFERENCES devices(id) ON DELETE CASCADE,
  name TEXT NOT NULL, path TEXT NOT NULL,
  mtime REAL NOT NULL DEFAULT 0, updated_at REAL NOT NULL,
  UNIQUE (device_id, path)
);
CREATE TABLE IF NOT EXISTS playlist_items (
  playlist_id TEXT NOT NULL REFERENCES playlists(id) ON DELETE CASCADE,
  pos INTEGER NOT NULL,
  track_id TEXT REFERENCES tracks(id) ON DELETE SET NULL,
  raw TEXT NOT NULL DEFAULT '',
  PRIMARY KEY (playlist_id, pos)
);
-- The tray: uploads and CD rips held on the server until written to a DAP.
CREATE TABLE IF NOT EXISTS stage_albums (
  id TEXT PRIMARY KEY,
  title TEXT NOT NULL DEFAULT '', albumartist TEXT NOT NULL DEFAULT '',
  year TEXT NOT NULL DEFAULT '', genre TEXT NOT NULL DEFAULT '',
  art TEXT NOT NULL DEFAULT '', source TEXT NOT NULL DEFAULT 'upload',
  format TEXT NOT NULL DEFAULT 'auto',
  created_at REAL NOT NULL
);
CREATE TABLE IF NOT EXISTS stage_tracks (
  id TEXT PRIMARY KEY,
  album_id TEXT NOT NULL REFERENCES stage_albums(id) ON DELETE CASCADE,
  ext TEXT NOT NULL,
  disc INTEGER NOT NULL DEFAULT 1, track INTEGER NOT NULL DEFAULT 0,
  title TEXT NOT NULL DEFAULT '', artist TEXT NOT NULL DEFAULT '',
  composer TEXT NOT NULL DEFAULT '',
  duration REAL NOT NULL DEFAULT 0, codec TEXT NOT NULL DEFAULT '',
  sample_rate INTEGER NOT NULL DEFAULT 0, bits INTEGER NOT NULL DEFAULT 0,
  channels INTEGER NOT NULL DEFAULT 0, bitrate INTEGER NOT NULL DEFAULT 0,
  size INTEGER NOT NULL DEFAULT 0, art TEXT NOT NULL DEFAULT '',
  name TEXT NOT NULL DEFAULT '', format TEXT NOT NULL DEFAULT '',
  gain REAL, album_gain REAL
);
CREATE INDEX IF NOT EXISTS tracks_album ON tracks(album_id, disc, track);
CREATE INDEX IF NOT EXISTS stage_tracks_album ON stage_tracks(album_id, disc, track);
"""


ADDED_COLUMNS = [
    ("devices", "max_rate", "INTEGER NOT NULL DEFAULT 0"),
    ("devices", "max_bits", "INTEGER NOT NULL DEFAULT 0"),
    ("devices", "playable", "TEXT NOT NULL DEFAULT ''"),
    ("devices", "backup_music", "INTEGER NOT NULL DEFAULT 1"),
    ("tracks", "gain", "REAL"),
    ("tracks", "album_gain", "REAL"),
    ("stage_tracks", "gain", "REAL"),
    ("stage_tracks", "album_gain", "REAL"),
    # Set by a restore: write the file back if the DAP no longer has it.
    ("playlists", "restored", "INTEGER NOT NULL DEFAULT 0"),
]


def upgrade_rows(con):
    """Bring rows written before `playable` existed up to date: from an old database, or an old backup."""
    from . import transcode
    for d in con.execute("SELECT id, max_rate, max_bits FROM devices WHERE max_rate > 0 OR max_bits > 0").fetchall():
        con.execute("UPDATE devices SET playable = ?, max_rate = 0, max_bits = 0 WHERE id = ?",
                    (transcode.from_limits(d["max_rate"], d["max_bits"]), d["id"]))


def reread_tracks(con):
    """Have the next scan read every file again: rows from before `gain` do not say which files
    carry a value already, and tags of WAV, AIFF and DSD used to be read as empty."""
    con.execute("UPDATE tracks SET mtime = 0")


def _connect():
    con = sqlite3.connect(DB_PATH, timeout=30)
    con.row_factory = sqlite3.Row
    con.execute("PRAGMA foreign_keys = ON")
    return con


def init():
    with _lock, _connect() as con:
        con.execute("PRAGMA journal_mode = WAL")
        ver = con.execute("PRAGMA user_version").fetchone()[0]
        if ver != SCHEMA_VERSION:
            # Pre-release schema change: the old server-side library model is not migrated.
            con.execute("PRAGMA foreign_keys = OFF")
            for (name,) in con.execute("SELECT name FROM sqlite_master WHERE type='table'").fetchall():
                if not name.startswith("sqlite_"):
                    con.execute(f"DROP TABLE {name}")
            con.execute(f"PRAGMA user_version = {SCHEMA_VERSION}")
        con.executescript(SCHEMA)
        # Columns added after a schema version shipped: add in place, keep the data.
        added = set()
        for table, col, ddl in ADDED_COLUMNS:
            cols = {r[1] for r in con.execute(f"PRAGMA table_info({table})").fetchall()}
            if col not in cols:
                con.execute(f"ALTER TABLE {table} ADD COLUMN {col} {ddl}")
                added.add(col)
        if "playable" in added:
            upgrade_rows(con)
        if "gain" in added:
            reread_tracks(con)


def q(sql, args=()):
    with _lock, _connect() as con:
        return [dict(r) for r in con.execute(sql, args).fetchall()]


def one(sql, args=()):
    rows = q(sql, args)
    return rows[0] if rows else None


def x(sql, args=(), quiet=False):
    global rev
    with _lock, _connect() as con:
        n = con.execute(sql, args).rowcount
    if n and not quiet:
        rev += 1
        _changed()
    return n


def many(sql, seq):
    global rev
    with _lock, _connect() as con:
        con.executemany(sql, seq)
    rev += 1
    _changed()


@contextmanager
def tx():
    """One connection for several statements, committed together (or not at all)."""
    global rev
    with _lock, _connect() as con:
        yield con
    rev += 1
    _changed()


def columns(table: str) -> list[str]:
    with _lock, _connect() as con:
        return [r[1] for r in con.execute(f"PRAGMA table_info({table})").fetchall()]


def bump():
    global rev
    rev += 1
    _changed()


def new_id():
    return uuid.uuid4().hex[:12]


def now():
    return time.time()


def update(table, row_id, fields: dict, allowed: set):
    fields = {k: v for k, v in fields.items() if k in allowed}
    if not fields:
        return 0
    cols = ", ".join(f"{k} = ?" for k in fields)
    return x(f"UPDATE {table} SET {cols} WHERE id = ?", (*fields.values(), row_id))
