#!/usr/bin/env bash
set -euo pipefail

# This internal pipeline must never be invoked in the live working copy.
if [[ ! -f build-inputs.json || "$(pwd -P)" != "$(cd "$(dirname "$0")/.." && pwd -P)" ]]; then
  echo "Run scripts/rebuild_questions.sh; raw writes require an isolated candidate." >&2
  exit 2
fi

SOURCE="$1"
DB="data/study.db"
PYTHON="$2"

"$PYTHON" scripts/build_bank.py --source "$SOURCE"
"$PYTHON" scripts/extend_all_subjects.py --source "$SOURCE"
"$PYTHON" scripts/add_apcs.py
"$PYTHON" scripts/normalize_question_structure.py --source "$SOURCE"
"$PYTHON" scripts/extract_question_text.py --source "$SOURCE"
"$PYTHON" scripts/review_crops.py
"$PYTHON" scripts/organize_questions.py --source "$SOURCE" --db "$DB"
"$PYTHON" scripts/import_pdf_questions.py --source "$SOURCE"
# Private, source-bound corrections survive a raw source rebuild.
if [[ -f data/private/question-reviews.json ]]; then
  "$PYTHON" -m scripts.apply_question_reviews --catalog data/catalog.json \
    --reviews data/private/question-reviews.json --output data/catalog.reviewed.json \
    --report data/private/question-review-report.json --source "$SOURCE" --rendered data/rendered
  mv data/catalog.reviewed.json data/catalog.json
fi
if [[ -f data/private/answer-evidence.json ]]; then
  "$PYTHON" -m scripts.apply_answer_evidence --catalog data/catalog.json \
    --evidence data/private/answer-evidence.json --output data/catalog.answers.json
  mv data/catalog.answers.json data/catalog.json
fi
# Preserve the separately imported official motorcycle bank across exam rebuilds.
if [[ -f data/private/motorcycle-preserved.json ]]; then
  "$PYTHON" -m scripts.import_motorcycle --merge-bank data/private/motorcycle-preserved.json \
    --catalog data/catalog.json --output data/catalog.motorcycle.json
  mv data/catalog.motorcycle.json data/catalog.json
fi
"$PYTHON" scripts/repair_question_materials.py --catalog data/catalog.json \
  --output data/catalog.materials.json --source "$SOURCE" --rendered data/rendered \
  --report data/private/question-materials-report.json
mv data/catalog.materials.json data/catalog.json
"$PYTHON" -m scripts.material_inventory --catalog data/catalog.json --private data/private \
  --rendered data/rendered --output data/private/material-inventory.json --term-output data/private/term.materials.json \
  --exam-report-output data/private/exam-materials-report.candidate.json
mv data/private/term.materials.json data/private/term.json
mv data/private/exam-materials-report.candidate.json data/private/exam-materials-report.json
"$PYTHON" scripts/import_question_catalog.py --db "$DB" \
  --json data/QUESTION_DB_AUDIT.json --markdown data/QUESTION_DB_AUDIT.md

"$PYTHON" scripts/import_pdf_questions.py --check --db "$DB" --source "$SOURCE"

echo "Isolated candidate rebuilt and audited."
