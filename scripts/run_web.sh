#!/usr/bin/env bash

set -euo pipefail
source "$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)/_common.sh"
load_env

PYTHON_BIN="$(python_bin)"
if [[ -z "$PYTHON_BIN" ]]; then
  echo "[FAIL] python3 not found. Run scripts/check_env.sh for help."
  exit 1
fi

if [[ ! -x "$PROJECT_ROOT/.venv/bin/python" ]]; then
  echo "[WARN] .venv not found. Creating it now..."
  python3 -m venv "$PROJECT_ROOT/.venv"
  PYTHON_BIN="$PROJECT_ROOT/.venv/bin/python"
fi

if ! "$PYTHON_BIN" - <<'PY' >/dev/null 2>&1
import flask, flask_cors, pymysql, cryptography
PY
then
  echo "[INFO] Installing Python dependencies..."
  "$PYTHON_BIN" -m pip install -r "$PROJECT_ROOT/requirements.txt"
fi

if [[ ! -f "$ENV_FILE" ]]; then
  echo "[WARN] .env not found. Using environment variables/defaults."
  echo "       For teammates, run: cp .env.example .env"
fi

echo "== Starting BiliAnalytics web app =="
echo "URL: http://127.0.0.1:5001"
cd "$PROJECT_ROOT/07_web_app"
"$PYTHON_BIN" app.py
