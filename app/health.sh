#!/usr/bin/env bash
set -euo pipefail
curl --fail --silent --show-error --max-time 3 \
  "http://127.0.0.1:${APP_PORT:-8000}/health/ready" >/dev/null
