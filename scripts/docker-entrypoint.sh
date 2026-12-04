#!/bin/sh
set -eu

DATA_FILE="${DATA_FILE:-/var/data/sales.csv}"
mkdir -p "$(dirname "$DATA_FILE")"
if [ ! -f "$DATA_FILE" ]; then
  cp /app/data/sales.csv "$DATA_FILE"
fi

exec uvicorn backend.app.main:app --host 0.0.0.0 --port "${PORT:-8000}"
