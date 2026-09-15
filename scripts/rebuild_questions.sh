#!/usr/bin/env bash
set -euo pipefail

SOURCE="${1:-/home/ubuntu/study-source}"
DB="${2:-data/study.db}"
PYTHON="${PYTHON:-.venv/bin/python}"

"$PYTHON" scripts/build_bank.py --source "$SOURCE"
"$PYTHON" scripts/extend_all_subjects.py --source "$SOURCE"
"$PYTHON" scripts/add_apcs.py
"$PYTHON" scripts/normalize_question_structure.py --source "$SOURCE"
"$PYTHON" scripts/extract_question_text.py --source "$SOURCE"
"$PYTHON" scripts/review_crops.py
"$PYTHON" scripts/import_question_catalog.py --db "$DB" \
  --json data/QUESTION_DB_AUDIT.json --markdown data/QUESTION_DB_AUDIT.md

echo "Question catalog rebuilt, versioned into SQLite, and audited. Restart the Study service to load the new active versions."
