#!/usr/bin/env python3
"""Version the rebuilt catalog into SQLite and fail closed on bad ready rows.

This intentionally uses app.import_catalog(), which deactivates old versions but
never deletes them.  Existing sessions, attempts and drafts therefore keep their
foreign-key references to the exact question version they used.
"""
from __future__ import annotations

import argparse
import os
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
# ``python scripts/import_question_catalog.py`` places scripts/ rather than
# the repository root on sys.path.
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))


def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument("--db", type=Path, default=ROOT / "data" / "study.db")
    parser.add_argument("--json", type=Path, default=ROOT / "data" / "QUESTION_DB_AUDIT.json")
    parser.add_argument("--markdown", type=Path, default=ROOT / "data" / "QUESTION_DB_AUDIT.md")
    args = parser.parse_args()

    # app reads this at import time.  Its module initialization invokes
    # import_catalog() once; call it explicitly too so this remains correct if
    # the initialization policy changes later.
    os.environ["STUDY_DB"] = str(args.db)
    import app
    from scripts.audit_question_db import audit_db, write_markdown

    app.import_catalog()
    report = audit_db(args.db)
    args.json.write_text(__import__("json").dumps(report, ensure_ascii=False, indent=2), encoding="utf-8")
    write_markdown(report, args.markdown)
    print(__import__("json").dumps({
        "database": str(args.db),
        "active_questions": report["active_questions"],
        "ready_questions": report["ready_questions"],
        "failed_ready_questions": report["failed_ready_questions"],
        "passed": report["passed"],
    }, ensure_ascii=False))
    if not report["passed"]:
        raise SystemExit(1)


if __name__ == "__main__":
    main()
