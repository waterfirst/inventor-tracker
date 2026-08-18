#!/usr/bin/env bash
set -euo pipefail

APP_HOST="${INVENTOR_TRACKER_HOST:-127.0.0.1}"
APP_PORT="${INVENTOR_TRACKER_PORT:-8000}"

if [ ! -x .venv/bin/python ]; then
  python3 -m venv .venv
fi

.venv/bin/python -m pip install -r requirements.txt
exec .venv/bin/python -m uvicorn backend.main:app --host "$APP_HOST" --port "$APP_PORT"
