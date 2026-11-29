"""SQLite access. One short-lived connection per call, serialised by a lock."""
import sqlite3
import threading
import time
import uuid

from .config import DB_PATH

_lock = threading.RLock()

SCHEMA = """
CREATE TABLE IF NOT EXISTS devices (
  id TEXT PRIMARY KEY,
  fs_uuid TEXT,
  usb_serial TEXT,
  nickname TEXT NOT NULL DEFAULT '',
  vendor TEXT NOT NULL DEFAULT '',
  model TEXT NOT NULL DEFAULT '',
  usb_id TEXT NOT NULL DEFAULT '',
  color INTEGER NOT NULL DEFAULT 0,
  music_root TEXT NOT NULL DEFAULT 'Music',
  path_template TEXT NOT NULL DEFAULT '{albumartist}/{album}/{discprefix}{track:02} {title}',
  automount INTEGER NOT NULL DEFAULT 1,
  created_at REAL NOT NULL,
  last_seen REAL
);
CREATE TABLE IF NOT EXISTS albums (
  id TEXT PRIMARY KEY,
  title TEXT NOT NULL DEFAULT '',
  albumartist TEXT NOT NULL DEFAULT '',
  year TEXT NOT NULL DEFAULT '',
  genre TEXT NOT NULL DEFAULT '',
  has_art INTEGER NOT NULL DEFAULT 0,
  art_rev INTEGER NOT NULL DEFAULT 0,
  mbid TEXT NOT NULL DEFAULT '',
  source TEXT NOT NULL DEFAULT 'upload',
  created_at REAL NOT NULL,
  updated_at REAL NOT NULL
);
CREATE TABLE IF NOT EXISTS tracks (
  id TEXT PRIMARY KEY,
  album_id TEXT NOT NULL REFERENCES albums(id) ON DELETE CASCADE,
  disc INTEGER NOT NULL DEFAULT 1,
  track INTEGER NOT NULL DEFAULT 0,
  title TEXT NOT NULL DEFAULT '',
  artist TEXT NOT NULL DEFAULT '',
  duration REAL NOT NULL DEFAULT 0,
  ext TEXT NOT NULL,
  codec TEXT NOT NULL DEFAULT '',
  sample_rate INTEGER NOT NULL DEFAULT 0,
  bits INTEGER NOT NULL DEFAULT 0,
  channels INTEGER NOT NULL DEFAULT 0,
  size INTEGER NOT NULL DEFAULT 0,
  has_art INTEGER NOT NULL DEFAULT 0
);
CREATE TABLE IF NOT EXISTS placements (
  device_id TEXT NOT NULL REFERENCES devices(id) ON DELETE CASCADE,
  album_id TEXT NOT NULL REFERENCES albums(id) ON DELETE CASCADE,
  synced_at REAL NOT NULL,
  PRIMARY KEY (device_id, album_id)
);
CREATE TABLE IF NOT EXISTS placed_files (
  device_id TEXT NOT NULL,
  album_id TEXT NOT NULL,
  rel_path TEXT NOT NULL,
  PRIMARY KEY (device_id, rel_path)
);
CREATE INDEX IF NOT EXISTS tracks_album ON tracks(album_id, disc, track);
"""


def _connect():
    con = sqlite3.connect(DB_PATH, timeout=30)
    con.row_factory = sqlite3.Row
    con.execute("PRAGMA foreign_keys = ON")
    return con


def init():
    with _lock, _connect() as con:
        con.execute("PRAGMA journal_mode = WAL")
        con.executescript(SCHEMA)


def q(sql, args=()):
    with _lock, _connect() as con:
        return [dict(r) for r in con.execute(sql, args).fetchall()]


def one(sql, args=()):
    rows = q(sql, args)
    return rows[0] if rows else None


def x(sql, args=()):
    with _lock, _connect() as con:
        cur = con.execute(sql, args)
        return cur.rowcount


def many(sql, seq):
    with _lock, _connect() as con:
        con.executemany(sql, seq)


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
