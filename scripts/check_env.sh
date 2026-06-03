#!/usr/bin/env bash

set -euo pipefail
source "$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)/_common.sh"
load_env

MYSQL_BIN="$(find_mysql)"
PYTHON_BIN="$(python_bin)"

echo "== BiliAnalytics environment check =="
echo "Project root : $PROJECT_ROOT"

if [[ -z "$PYTHON_BIN" ]]; then
  echo "[FAIL] python3 not found. Install Python 3.10 or 3.11 first."
  exit 1
fi
echo "[OK] Python    : $("$PYTHON_BIN" --version 2>&1)"

if [[ -z "$MYSQL_BIN" ]]; then
  echo "[FAIL] mysql client not found. Install MySQL or add mysql to PATH."
  exit 1
fi
echo "[OK] MySQL CLI : $("$MYSQL_BIN" --version)"

if [[ ! -f "$ENV_FILE" ]]; then
  echo "[WARN] .env not found. Copy .env.example to .env and fill BILIBILI_DB_PASSWORD."
else
  echo "[OK] .env      : found"
fi

if [[ -x "$PROJECT_ROOT/.venv/bin/python" ]]; then
  if "$PROJECT_ROOT/.venv/bin/python" - <<'PY' >/dev/null 2>&1
import flask, flask_cors, pymysql, cryptography
PY
  then
    echo "[OK] Python deps: Flask, Flask-CORS, PyMySQL and cryptography installed"
  else
    echo "[WARN] Python deps missing. Run: ./.venv/bin/python -m pip install -r requirements.txt"
  fi
else
  echo "[WARN] .venv not found. run_web.sh can create/use it after dependencies are installed."
fi

echo
echo "Database target: ${BILIBILI_DB_USER}@${BILIBILI_DB_HOST}:${BILIBILI_DB_PORT}/${BILIBILI_DB_NAME}"
