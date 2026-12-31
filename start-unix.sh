#!/usr/bin/env bash
set -euo pipefail

SCRIPT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
cd "$SCRIPT_DIR"

HOST="${LOCALAI_HOST:-127.0.0.1}"
PORT="${LOCALAI_PORT:-8787}"
CTRL_PORT="${LOCALAI_CONTROL_PORT:-8786}"
BASE_URL="${LOCALAI_BASE_URL:-http://127.0.0.1:8080/v1}"

# Pick Python 3.10+ interpreter
if [[ -x "$SCRIPT_DIR/.venv/bin/python" ]]; then
  PY="$SCRIPT_DIR/.venv/bin/python"
else
  PY_SYS="$(command -v python3 || command -v python || true)"
  if [[ -z "$PY_SYS" ]]; then
    echo "Hata: Python 3 bulunamadi. Lutfen python3 kurun." >&2
    exit 1
  fi
  echo "Sanal ortam (.venv) olusturuluyor..."
  "$PY_SYS" -m venv "$SCRIPT_DIR/.venv"
  PY="$SCRIPT_DIR/.venv/bin/python"
  "$PY" -m pip install --upgrade pip
  "$PY" -m pip install -r "$SCRIPT_DIR/requirements.txt"
fi

# Open default browser shortly after server starts (unless disabled)
if [[ "${LOCALAI_NO_BROWSER:-0}" != "1" ]]; then
  (
    for _ in $(seq 1 30); do
      if command -v curl >/dev/null 2>&1 && curl -fsS "http://127.0.0.1:${PORT}/api/ping" >/dev/null 2>&1; then
        break
      fi
      sleep 0.5
    done
    URL="http://127.0.0.1:${PORT}"
    if [[ "$(uname -s)" == "Darwin" ]]; then
      open "$URL" >/dev/null 2>&1 || true
    elif command -v xdg-open >/dev/null 2>&1; then
      xdg-open "$URL" >/dev/null 2>&1 || true
    fi
  ) &
fi

echo "LocalAI Studio baslatiliyor -> http://127.0.0.1:${PORT}"
exec "$PY" "$SCRIPT_DIR/supervisor.py" \
  --host "$HOST" \
  --port "$PORT" \
  --control-port "$CTRL_PORT" \
  --base-url "$BASE_URL" \
  --no-browser \
  "$@"
