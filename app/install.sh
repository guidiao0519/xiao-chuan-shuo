#!/usr/bin/env bash
set -euo pipefail
cd "$(dirname "$0")"

python3 -m venv .venv
.venv/bin/python -m pip install --upgrade pip
.venv/bin/python -m pip install --no-cache-dir -r backend/requirements.txt

npm --prefix frontend ci
npm --prefix frontend run build

PYTHONPATH=backend .venv/bin/python backend/init_db.py
