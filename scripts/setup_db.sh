#!/usr/bin/env bash

set -euo pipefail
source "$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)/_common.sh"
load_env

MYSQL_BIN="$(find_mysql)"
PYTHON_BIN="$(python_bin)"

if [[ -z "$MYSQL_BIN" ]]; then
  echo "[FAIL] mysql client not found. Run scripts/check_env.sh for help."
  exit 1
fi

if [[ -z "$PYTHON_BIN" ]]; then
  echo "[FAIL] python3 not found. Run scripts/check_env.sh for help."
  exit 1
fi

if [[ ! -f "$ENV_FILE" ]]; then
  echo "[FAIL] .env not found."
  echo "       Run: cp .env.example .env"
  echo "       Then edit .env and fill BILIBILI_DB_PASSWORD."
  exit 1
fi

if [[ "${BILIBILI_DB_PASSWORD:-}" == "your_mysql_password_here" ]]; then
  echo "[FAIL] Please edit .env and set BILIBILI_DB_PASSWORD."
  exit 1
fi

echo "== Setting up MySQL database =="
echo "Database: $BILIBILI_DB_NAME"
echo
echo "This will DROP and recreate database '$BILIBILI_DB_NAME'."
read -r -p "Continue? Type YES: " confirm
if [[ "$confirm" != "YES" ]]; then
  echo "Cancelled."
  exit 0
fi

echo "[1/3] Creating schema..."
# schema.sql currently creates bilibili_dbms by name. Keep DB name aligned with .env.
if [[ "$BILIBILI_DB_NAME" != "bilibili_dbms" ]]; then
  echo "[FAIL] schema.sql currently expects BILIBILI_DB_NAME=bilibili_dbms."
  echo "       Please set BILIBILI_DB_NAME=bilibili_dbms in .env."
  exit 1
fi
build_mysql_args_without_db
"$MYSQL_BIN" "${MYSQL_ARGS[@]}" < "$PROJECT_ROOT/11_dbms/sql/schema.sql"

echo "[2/3] Generating local CSV import SQL..."
LOAD_SQL="$("$PYTHON_BIN" "$PROJECT_ROOT/scripts/generate_load_sql.py")"

echo "[3/3] Importing CSV files..."
build_mysql_args_with_db
"$MYSQL_BIN" --local-infile=1 "${MYSQL_ARGS[@]}" < "$LOAD_SQL"

echo
echo "[OK] Database imported. Row counts:"
build_mysql_args_with_db
"$MYSQL_BIN" "${MYSQL_ARGS[@]}" < "$PROJECT_ROOT/11_dbms/sql/verify_counts.sql"

echo
echo "Next: ./scripts/run_web.sh"
