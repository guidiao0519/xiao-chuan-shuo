#!/usr/bin/env bash
# start.sh — 公网版本业务进程，由 systemd 拉起
set -euo pipefail
cd "$(dirname "$0")"

export APP_PORT="${APP_PORT:-8000}"
exec .venv/bin/python -m uvicorn backend.app:app \
  --host 127.0.0.1 \
  --port "${APP_PORT}" \
  --proxy-headers \
  --forwarded-allow-ips=127.0.0.1
