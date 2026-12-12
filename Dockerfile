# ---- web UI (React + TypeScript, built with Vite) --------------------------
# The output is static files, so build it natively even for other platforms.
FROM --platform=$BUILDPLATFORM node:22-bookworm-slim AS web
WORKDIR /src/frontend
COPY frontend/package.json frontend/package-lock.json ./
RUN npm ci --no-audit --no-fund
COPY frontend/ ./
# vite.config.ts writes to ../web
RUN npm run build

# ---- server ----------------------------------------------------------------
FROM python:3.12-slim-bookworm

# util-linux: lsblk/mount/umount, exfat/vfat: filesystem helpers,
# cdparanoia: secure CD-DA extraction, eject: last resort for opening the tray,
# ffmpeg: encoding,
# tzdata: TZ= in compose.yaml takes effect (backup names use local time).
RUN apt-get update \
 && apt-get install -y --no-install-recommends \
      util-linux mount udev exfatprogs dosfstools cdparanoia eject ffmpeg tzdata \
 && rm -rf /var/lib/apt/lists/*

WORKDIR /app
COPY requirements.txt .
RUN pip install --no-cache-dir -r requirements.txt
COPY app ./app
COPY --from=web /src/web ./web

ENV DAPDOCK_DATA=/data \
    DAPDOCK_BACKUP_DIR=/backups \
    DAPDOCK_MOUNT_ROOT=/mnt/dap \
    PYTHONUNBUFFERED=1
VOLUME ["/data", "/backups"]
EXPOSE 8080
HEALTHCHECK --interval=30s --timeout=5s CMD python -c "import urllib.request;urllib.request.urlopen('http://127.0.0.1:8080/api/state',timeout=4)"
# Open /api/events streams never finish on their own; do not wait for them on stop.
CMD ["uvicorn", "app.main:app", "--host", "0.0.0.0", "--port", "8080", "--timeout-graceful-shutdown", "2"]
