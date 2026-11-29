FROM python:3.12-slim-bookworm

# util-linux: lsblk/mount/umount, exfat/vfat: filesystem helpers,
# cdparanoia: secure CD-DA extraction, ffmpeg: FLAC encoding.
RUN apt-get update \
 && apt-get install -y --no-install-recommends \
      util-linux mount udev exfatprogs dosfstools cdparanoia ffmpeg \
 && rm -rf /var/lib/apt/lists/*

WORKDIR /app
COPY requirements.txt .
RUN pip install --no-cache-dir -r requirements.txt
COPY app ./app
COPY web ./web

ENV DAPDOCK_DATA=/data \
    DAPDOCK_MOUNT_ROOT=/mnt/dap \
    PYTHONUNBUFFERED=1
VOLUME ["/data"]
EXPOSE 8080
HEALTHCHECK --interval=30s --timeout=5s CMD python -c "import urllib.request;urllib.request.urlopen('http://127.0.0.1:8080/api/state',timeout=4)"
CMD ["uvicorn", "app.main:app", "--host", "0.0.0.0", "--port", "8080"]
