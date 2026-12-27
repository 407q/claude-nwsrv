#!/usr/bin/env bash
# End-to-end smoke test against two simulated DAPs. Used by CI; runs locally too.
#
#   scripts/smoke.sh            # uses python/uvicorn from PATH
#
# Starts the server on a throwaway data directory, fills it with
# scripts/demo_seed.py, then checks the result with scripts/smoke_check.py.
# Needs ffmpeg and the packages in requirements.txt.
set -euo pipefail
cd "$(dirname "$0")/.."

PORT="${PORT:-8765}"
WORK="$(mktemp -d)"
mkdir -p "$WORK/dap1" "$WORK/dap2"
# The two are volumes of one body, as the internal memory and the card of a DAP are.
echo '{"unit":"1-3","lun":0,"slots":2,"model":"Simulated dap1"}' > "$WORK/dap1/.fake-device.json"
echo '{"unit":"1-3","lun":1,"slots":2,"model":"Simulated dap2"}' > "$WORK/dap2/.fake-device.json"
URL="http://127.0.0.1:$PORT"

DAPDOCK_DATA="$WORK/data" DAPDOCK_BACKUP_DIR="$WORK/backups" DAPDOCK_MOUNT_ROOT="$WORK/mnt" \
DAPDOCK_FAKE_DEVICES="$WORK/dap1,$WORK/dap2" DAPDOCK_OFFLINE=1 \
  python -m uvicorn app.main:app --host 127.0.0.1 --port "$PORT" > "$WORK/server.log" 2>&1 &
SERVER=$!
cleanup() {
  status=$?
  kill "$SERVER" 2>/dev/null || true
  wait "$SERVER" 2>/dev/null || true
  if [ "$status" -ne 0 ]; then
    echo "---- server log ----"
    cat "$WORK/server.log"
  fi
  rm -rf "$WORK"
}
trap cleanup EXIT

for _ in $(seq 60); do
  if python -c "import urllib.request; urllib.request.urlopen('$URL/api/state', timeout=2)" 2>/dev/null; then
    break
  fi
  if ! kill -0 "$SERVER" 2>/dev/null; then
    echo "server exited during startup"; exit 1
  fi
  sleep 1
done

python scripts/format_check.py
python scripts/demo_seed.py "$URL"
python scripts/smoke_check.py "$URL" "$WORK/dap1" "$WORK/dap2"

if grep -q "Traceback" "$WORK/server.log"; then
  echo "FAIL: the server logged a traceback"; exit 1
fi
