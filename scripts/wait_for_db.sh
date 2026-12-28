#!/usr/bin/env bash

set -euo pipefail

CUBRID_HOST="${CUBRID_HOST:-localhost}"
CUBRID_PORT="${CUBRID_PORT:-33000}"
TIMEOUT_SECONDS=120
SLEEP_SECONDS=2

check_port() {
  python3 - "$1" "$2" <<'PY'
import socket
import sys

host = sys.argv[1]
port = int(sys.argv[2])
sock = socket.socket(socket.AF_INET, socket.SOCK_STREAM)
sock.settimeout(1)
try:
    result = sock.connect_ex((host, port))
finally:
    sock.close()
sys.exit(0 if result == 0 else 1)
PY
}

start_time="$(date +%s)"
echo "Waiting for CUBRID at ${CUBRID_HOST}:${CUBRID_PORT}"

while true; do
  if check_port "${CUBRID_HOST}" "${CUBRID_PORT}"; then
    echo "CUBRID is reachable."
    exit 0
  fi

  now="$(date +%s)"
  elapsed=$((now - start_time))
  if [ "${elapsed}" -ge "${TIMEOUT_SECONDS}" ]; then
    echo "Timed out after ${TIMEOUT_SECONDS}s waiting for CUBRID."
    exit 1
  fi

  echo "Still waiting... (${elapsed}s elapsed)"
  sleep "${SLEEP_SECONDS}"
done
