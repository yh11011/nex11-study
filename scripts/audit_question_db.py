"""Audit the *deployed SQLite question bank*, not just source/catalog files.

Run after rebuilding the catalog and restarting (or otherwise calling import_catalog)
so this script examines exactly what the Study API will read from
question_versions.content.

Exit code 0 means every active ready question passed the structural checks. Exit
code 1 means at least one ready question should not be served until repaired.
"""
from __future__ import annotations

import argparse
import json
import re
import sqlite3
from collections import Counter
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
DEFAULT_DB = ROOT / "data" / "study.db"
ANSWER_MARKERS = ("參考答案", "試題答案", "試題詳解", "簡答對照表", "正確答案")
GENERIC_PROMPTS = ("請依原題作答", "請依下方原卷作答", "來源逐題文字不完整", "來源文字不完整")
CONTEXT_CUES = ("依據甲文", "依據乙文", "根據上文", "依據上文", "根據本文", "根據文章", "由上文", "上述文章")


def compact(text: str) -> str:
    return re.sub(r"\s+", "", str(text or ""))


def option_labels(body: str) -> set[str]:
    labels = set(re.findall(r"(?m)^\s*[（(]?([A-E])[）).．、]\s*", body, re.I))
    if labels:
        return {value.upper() for value in labels}
    return set(re.findall(r"(?m)^\s*[（(]?([1-5])[）).．、]\s*", body))


def audit_question(q: dict) -> list[str]:
    problems: list[str] = []
    body = str(q.get("body", "")).strip()
    dense = compact(body)
    kind = q.get("kind")
    options = [str(value) for value in q.get("options") or []]
    correct = [str(value) for value in q.get("correct") or []]
    grading = q.get("grading") or ("auto" if kind in ("single", "multiple") and correct else "self")
    labels = option_labels(body)

    if len(dense) < 12:
        problems.append("題幹過短或為空")
    if re.fullmatch(r"[\d０-９A-Ja-j.．、,，:：;；()（）\[\]\-–—/]+", dense or "x"):
        problems.append("題幹只有題號／標點")
    if any(marker in body for marker in ANSWER_MARKERS):
        problems.append("題幹混入答案／詳解標記")
    if any(marker in body for marker in GENERIC_PROMPTS):
        problems.append("題幹仍是圖片／原卷提示文字，不是正式題目")
    if q.get("text_status") == "image_fallback":
        problems.append("文字擷取仍為 image_fallback")

    if kind in ("single", "multiple"):
        if len(options) < 2:
            problems.append("選擇題沒有足夠選項")
        if labels and not labels.issubset(set(options)):
            problems.append("題幹選項與 options 欄位不一致")
        if grading == "auto":
            if not correct:
                problems.append("自動判分選擇題缺少 correct")
            elif not set(correct).issubset(set(options)):
                problems.append("correct 不在 options 中")
        elif grading != "record":
            problems.append(f"選擇題 grading={grading!r} 無法正確處理")
    elif kind == "written":
        if options:
            problems.append("非選題卻帶有選項，可能分類錯誤")
        if len(labels) >= 3:
            problems.append("題幹明顯含完整選項但 kind=written，可能被誤判為非選題")
    else:
        problems.append(f"未知 kind={kind!r}")

    # A short dependent prompt such as "依據甲文" is usually unusable when the
    # shared passage was lost during segmentation. Long bodies are allowed because
    # they normally contain the passage followed by the dependent question.
    if any(cue in body for cue in CONTEXT_CUES) and len(dense) < 350:
        problems.append("題目引用前文但題幹過短，疑似缺少共用文章")

    return problems


def audit_db(db_path: Path) -> dict:
    conn = sqlite3.connect(db_path)
    conn.row_factory = sqlite3.Row
    try:
        rows = conn.execute(
            "SELECT id, source_id, status, content FROM question_versions WHERE active=1 ORDER BY source_id"
        ).fetchall()
    finally:
        conn.close()

    failures = []
    subjects = Counter()
    origins = Counter()
    grading = Counter()
    for row in rows:
        q = json.loads(row["content"])
        subjects[q.get("subject", "?")] += 1
        origins[q.get("text_origin", "unknown")] += 1
        grading[q.get("grading", "legacy")] += 1
        if row["status"] != "ready":
            continue
        problems = audit_question(q)
        if problems:
            failures.append({
                "id": row["id"],
                "source_id": row["source_id"],
                "subject": q.get("subject"),
                "year": q.get("year"),
                "number": q.get("number"),
                "kind": q.get("kind"),
                "text_status": q.get("text_status"),
                "problems": problems,
                "body_preview": str(q.get("body", ""))[:240].replace("\n", " "),
            })

    return {
        "database": str(db_path),
        "active_questions": len(rows),
        "ready_questions": sum(row["status"] == "ready" for row in rows),
        "failed_ready_questions": len(failures),
        "passed": not failures,
        "subjects": dict(subjects),
        "text_origins": dict(origins),
        "grading": dict(grading),
        "failures": failures,
    }


def write_markdown(report: dict, target: Path) -> None:
    lines = [
        "# Study SQLite 題庫稽核",
        "",
        f"- DB：`{report['database']}`",
        f"- Active：{report['active_questions']}",
        f"- Ready：{report['ready_questions']}",
        f"- 失敗：{report['failed_ready_questions']}",
        f"- 結果：{'PASS' if report['passed'] else 'FAIL'}",
        "",
    ]
    if report["failures"]:
        lines += ["## 不可直接發布的題目", ""]
        for item in report["failures"]:
            lines.append(
                f"- `{item['source_id']}`（{item['subject']} {item['year']} #{item['number']}）："
                + "；".join(item["problems"])
                + f"。預覽：{item['body_preview']}"
            )
    target.write_text("\n".join(lines), encoding="utf-8")


def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument("--db", type=Path, default=DEFAULT_DB)
    parser.add_argument("--json", type=Path)
    parser.add_argument("--markdown", type=Path)
    args = parser.parse_args()
    if not args.db.exists():
        raise SystemExit(f"database not found: {args.db}")
    report = audit_db(args.db)
    payload = json.dumps(report, ensure_ascii=False, indent=2)
    print(payload)
    if args.json:
        args.json.write_text(payload, encoding="utf-8")
    if args.markdown:
        write_markdown(report, args.markdown)
    raise SystemExit(0 if report["passed"] else 1)


if __name__ == "__main__":
    main()
