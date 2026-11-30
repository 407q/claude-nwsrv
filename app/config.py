"""Runtime configuration from environment variables (defaults for app settings)."""
import os
from pathlib import Path

DATA_DIR = Path(os.environ.get("DAPDOCK_DATA", "/data"))
DB_PATH = DATA_DIR / "dapdock.sqlite3"
ART_DIR = DATA_DIR / "art"          # content-addressed artwork cache
STAGING_DIR = DATA_DIR / "tray"     # uploads and CD rips waiting to be written to a DAP
# Backups (with the DAPs' music) live apart from the data: another disk, and they survive losing it.
BACKUP_DIR = Path(os.environ.get("DAPDOCK_BACKUP_DIR", "/backups"))
MOUNT_ROOT = Path(os.environ.get("DAPDOCK_MOUNT_ROOT", "/mnt/dap"))
# The built web UI (frontend/ → npm run build). The Docker image puts it here too.
WEB_DIR = Path(os.environ.get("DAPDOCK_WEB", Path(__file__).resolve().parent.parent / "web"))

CD_DEVICE = os.environ.get("DAPDOCK_CD_DEVICE", "/dev/sr0")
MB_CONTACT = os.environ.get("DAPDOCK_MB_CONTACT", "")
OFFLINE = os.environ.get("DAPDOCK_OFFLINE", "") != ""

# Development aid: comma separated directories that behave like USB volumes.
FAKE_DEVICES = [p for p in os.environ.get("DAPDOCK_FAKE_DEVICES", "").split(",") if p]
SCAN_INTERVAL = float(os.environ.get("DAPDOCK_SCAN_INTERVAL", "2"))

for d in (DATA_DIR, ART_DIR, STAGING_DIR, BACKUP_DIR):
    d.mkdir(parents=True, exist_ok=True)
