"""Runtime configuration, all overridable through environment variables."""
import os
from pathlib import Path

DATA_DIR = Path(os.environ.get("DAPDOCK_DATA", "/data"))
LIBRARY_DIR = DATA_DIR / "library"
DB_PATH = DATA_DIR / "dapdock.sqlite3"
MOUNT_ROOT = Path(os.environ.get("DAPDOCK_MOUNT_ROOT", "/mnt/dap"))
WEB_DIR = Path(__file__).resolve().parent.parent / "web"

# Optical drive. Empty string disables CD features.
CD_DEVICE = os.environ.get("DAPDOCK_CD_DEVICE", "/dev/sr0")

# MusicBrainz asks clients to identify themselves. Contact is optional.
MB_CONTACT = os.environ.get("DAPDOCK_MB_CONTACT", "self-hosted")
USER_AGENT = f"DapDock/0.1 ( {MB_CONTACT} )"
ONLINE = os.environ.get("DAPDOCK_OFFLINE", "") == ""

# Development aid: comma separated directories that behave like USB volumes.
FAKE_DEVICES = [p for p in os.environ.get("DAPDOCK_FAKE_DEVICES", "").split(",") if p]

SCAN_INTERVAL = float(os.environ.get("DAPDOCK_SCAN_INTERVAL", "2"))

for d in (DATA_DIR, LIBRARY_DIR):
    d.mkdir(parents=True, exist_ok=True)
