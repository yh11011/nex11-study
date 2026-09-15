#!/usr/bin/env bash
set -euo pipefail

SOURCE="${1:-/home/ubuntu/study-source}"
PYTHON="${PYTHON:-.venv/bin/python}"

"$PYTHON" scripts/build_bank.py --source "$SOURCE"
"$PYTHON" scripts/extend_all_subjects.py --source "$SOURCE"
"$PYTHON" scripts/add_apcs.py
"$PYTHON" scripts/normalize_question_structure.py --source "$SOURCE"
"$PYTHON" scripts/extract_question_text.py --source "$SOURCE"
"$PYTHON" scripts/review_crops.py

echo "Question catalog rebuilt. Restart Study so import_catalog() versions it into SQLite."
echo "Then run: $PYTHON scripts/audit_question_db.py --db data/study.db --markdown data/QUESTION_DB_AUDIT.md"
