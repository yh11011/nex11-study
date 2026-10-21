#!/usr/bin/env bash
set -euo pipefail
# All raw pipeline writes occur in a private candidate directory.
SOURCE="${1:-/home/ubuntu/study-source}"
DB="${2:-data/study.db}"
PYTHON="${PYTHON:-.venv/bin/python}"
exec "$PYTHON" scripts/rebuild_questions.py --source "$SOURCE" --db "$DB" "${@:3}"
