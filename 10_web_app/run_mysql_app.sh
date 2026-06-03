#!/usr/bin/env bash
set -euo pipefail

# Backward-compatible wrapper. Prefer running from the project root:
#   ./scripts/run_web.sh

cd "$(dirname "$0")/.."
./scripts/run_web.sh
