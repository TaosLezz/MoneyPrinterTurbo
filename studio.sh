#!/usr/bin/env sh
# Studio launcher for macOS and Linux. Usage: ./studio.sh [start|build|status|stop|legacy] [--dev] [--no-browser]
ROOT=$(CDPATH= cd -- "$(dirname -- "$0")" && pwd)
PY="$ROOT/.venv/bin/python"
if [ ! -x "$PY" ]; then
  echo "Chưa có môi trường Python của dự án (.venv)."
  echo "Chạy trong thư mục này: uv sync --frozen"
  exit 1
fi
cd "$ROOT" || exit 1
PYTHONUTF8=1 exec "$PY" -X utf8 -m app.studio.launcher "$@"
