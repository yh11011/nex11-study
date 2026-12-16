---
name: question-bank-ingest
description: >-
  Use this skill whenever the user asks to import, digitize, clean, repair, or
  update exam papers or questions (school term exams, GSAT/學測, APCS concept/coding,
  or other exam PDFs/Markdown/HTML) into the Study SQLite question bank (`data/study.db`).
  Enforces pure electronic rendering (KaTeX math, fenced IDE code, structured choices,
  pure figure crops without original page/stem screenshots) and atomic single-paper upserts.
---

# Study Question Bank Ingest & Management Runbook

Follow this runbook to convert raw exam source files into structured, verified,
100% electronic questions in `data/study.db` without full-database rebuilds or
attaching original full-page/full-question screenshots.

## Non-Negotiable Rules

1. **Official checkout only**: Always run in `/home/ubuntu/nex11/study`. Never commit raw exam PDFs, private manifests, or `data/private/` contents to Git.
2. **No original page or full-question screenshots**:
   - Pure text, math formulas, tables, and source code MUST be digitized into Markdown / KaTeX (`$...$`) / fenced code blocks (```` ```python ```` or ```` ```c ````) with `images: []`.
   - Only questions that genuinely require a diagram/map/circuit/graph (`如圖`, `圖 1`, or graph choices) may attach a **pure cropped illustration** (`figure-<sha24>.png` in `data/rendered/`, excluding surrounding question stem and option text).
3. **Strict `ready` gate**: Never invent answers for answerless questions. Every `ready` question must pass `bank_cli.py validate-paper` with 0 errors and 0 PDF Private Use Area (`\uE000`–`\uF8FF`) characters.
4. **Atomic single-paper upsert**: Use `bank_cli.py upsert-paper` to insert or update an individual exam paper (`exam_papers` + `question_passages` + `question_catalog` + `question_versions` + `question_fts`) while leaving all other papers and all user attempts/drafts untouched.

## 5-Step Workflow

### Step 1 — Triage the Raw Source File
Stage raw files under `data/private/staging/` and inspect layout, PUA math glyphs, embedded figures, and column structure:

```bash
.venv/bin/python scripts/bank_cli.py inspect-source data/private/staging/input.pdf
```

Check `recommended_pipeline`, `pua_symbol_chars`, `embedded_figure_rects`, and `is_scanned_only` in the JSON output.

### Step 2 — Extract into a Canonical Paper Package JSON
Produce a `<paper_id>.paper.json` under `data/private/staging/` conforming to [paper-package-schema.md](./references/paper-package-schema.md):

- For **APCS 2-column concept PDFs**:
  ```bash
  .venv/bin/python scripts/bank_cli.py extract-apcs-paper \
    --pdf data/private/staging/concept.pdf --exam 2025-範例-Python --lang Python \
    -o data/private/staging/apcs-2025-python.paper.json
  ```
- For **GSAT / School Term PDFs or custom Markdown**:
  Use the helpers in `scripts/pdf_digitizer.py` (`extract_clean_page_text`, `normalize_pua_text`, `extract_pure_figures_in_band`). Read [pdf-math-and-code-guide.md](./references/pdf-math-and-code-guide.md) when handling Symbol/MT-Extra math fonts, vertical fractions, or figure bands.
- Ensure `paper_order` (`1..N`) and unique `slot_key` strictly follow the original exam paper order, and group shared reading contexts into `passages`.

### Step 3 — Validate Quality & Auto-Tagging (Dry-Run Gate)
Run the validator before touching SQLite:

```bash
.venv/bin/python scripts/bank_cli.py validate-paper data/private/staging/<paper_id>.paper.json
```

Verify:
- `valid: true` and `errors: []`
- `auto_classified_tags` accurately reflects curriculum units / sub-subjects (e.g. 自然 → 物理/化學/生物/地科; 社會 → 歷史/地理/公民).

### Step 4 — Atomic Upsert into `data/study.db`
Commit the validated paper into SQLite and `data/private/published-papers.json` (creates an automatic pre-upsert backup in `data/private/backups/`):

```bash
.venv/bin/python scripts/bank_cli.py upsert-paper data/private/staging/<paper_id>.paper.json
```

### Step 5 — Audit & Verify
Check paper readiness and run targeted API tests:

```bash
.venv/bin/python scripts/bank_cli.py list-papers --track <term|gsat|apcs>
.venv/bin/python scripts/bank_cli.py audit-db
.venv/bin/python -m pytest -q tests/test_question_bank.py tests/test_api.py
```
