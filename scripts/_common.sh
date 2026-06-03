#!/usr/bin/env bash

set -euo pipefail

PROJECT_ROOT="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"
ENV_FILE="$PROJECT_ROOT/.env"

load_env() {
  if [[ -f "$ENV_FILE" ]]; then
    set -a
    # shellcheck disable=SC1090
    source "$ENV_FILE"
    set +a
  fi

  export BILIBILI_DB_HOST="${BILIBILI_DB_HOST:-127.0.0.1}"
  export BILIBILI_DB_PORT="${BILIBILI_DB_PORT:-3306}"
  export BILIBILI_DB_USER="${BILIBILI_DB_USER:-root}"
  export BILIBILI_DB_NAME="${BILIBILI_DB_NAME:-bilibili_dbms}"
  export BILIBILI_SECRET_KEY="${BILIBILI_SECRET_KEY:-dev-secret-key-change-for-your-team}"
}

find_mysql() {
  if command -v mysql >/dev/null 2>&1; then
    command -v mysql
    return
  fi

  for candidate in \
    /usr/local/mysql/bin/mysql \
    /opt/homebrew/bin/mysql \
    /usr/local/bin/mysql
  do
    if [[ -x "$candidate" ]]; then
      echo "$candidate"
      return
    fi
  done

  echo ""
}

python_bin() {
  if [[ -x "$PROJECT_ROOT/.venv/bin/python" ]]; then
    echo "$PROJECT_ROOT/.venv/bin/python"
  elif command -v python3 >/dev/null 2>&1; then
    command -v python3
  else
    echo ""
  fi
}

build_mysql_args_without_db() {
  MYSQL_ARGS=(-h "$BILIBILI_DB_HOST" -P "$BILIBILI_DB_PORT" -u "$BILIBILI_DB_USER")
  if [[ -n "${BILIBILI_DB_PASSWORD:-}" && "$BILIBILI_DB_PASSWORD" != "your_mysql_password_here" ]]; then
    MYSQL_ARGS+=("-p$BILIBILI_DB_PASSWORD")
  fi
}

build_mysql_args_with_db() {
  MYSQL_ARGS=(-h "$BILIBILI_DB_HOST" -P "$BILIBILI_DB_PORT" -u "$BILIBILI_DB_USER")
  if [[ -n "${BILIBILI_DB_PASSWORD:-}" && "$BILIBILI_DB_PASSWORD" != "your_mysql_password_here" ]]; then
    MYSQL_ARGS+=("-p$BILIBILI_DB_PASSWORD")
  fi
  MYSQL_ARGS+=("$BILIBILI_DB_NAME")
}
