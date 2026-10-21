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
ANSWER_SNIPPET = re.compile(
    r"^\s*(?:第\s*)?\d{1,3}\s*[.．、]\s*(?:答案\s*[:：]?\s*)?(?:[（(]?[A-E1-5][）)]?\s*)+[。．，,；;：:]",
    re.I,
)


def compact(text: str) -> str:
    return re.sub(r"\s+", "", str(text or ""))


def option_labels(body: str) -> set[str]:
    """Return labels actually printed in the prompt.

    PDF extraction often puts all choices on one line, so line-anchored matching
    silently accepted a body which contained no choices at all.  Parenthesised
    choice labels are unambiguous in both the source Markdown and extracted PDF
    text; accepting the inline form makes this check useful for both layouts.
    """
    labels = set(re.findall(r"[（(]\s*([A-E])\s*[）)]", body, re.I))
    if labels:
        return {value.upper() for value in labels}
    return set(re.findall(r"[（(]\s*([1-5])\s*[）)]", body))


def audit_question(q: dict) -> list[str]:
    problems: list[str] = []
    try:
        from scripts.visual_materials import visual_problem
    except ModuleNotFoundError:
        from visual_materials import visual_problem
    if q.get('visual_materials') or (q.get('images') and q.get('status')=='ready'):
        finding=visual_problem(q)
        if finding:problems.append(finding)
    if '聽力' in q.get('source_id','') and not q.get('audio_materials'):
        problems.append('聽力題缺少已核對的完整題目／音檔')
    body = str(q.get("body", "")).strip()
    dense = compact(body)
    kind = q.get("kind")
    options = [str(value) for value in q.get("options") or []]
    correct = [str(value) for value in q.get("correct") or []]
    grading = q.get("grading") or ("auto" if kind in ("single", "multiple") and correct else "self")
    labels = option_labels(body)
    if options and all(value in "12345" and len(value) == 1 for value in options):
        labels = set(re.findall(r"[（(]\s*([1-5])\s*[）)]", body))

    if len(dense) < 12:
        problems.append("題幹過短或為空")
    if re.fullmatch(r"[\d０-９A-Ja-j.．、,，:：;；()（）\[\]\-–—/]+", dense or "x"):
        problems.append("題幹只有題號／標點")
    if any(marker in body for marker in ANSWER_MARKERS):
        problems.append("題幹混入答案／詳解標記")
    if ANSWER_SNIPPET.search(body):
        problems.append("題幹疑似只有答案選項與解析，不是原始問題")
    if any(marker in body for marker in GENERIC_PROMPTS):
        problems.append("題幹仍是圖片／原卷提示文字，不是正式題目")
    if q.get("text_status") == "image_fallback":
        problems.append("文字擷取仍為 image_fallback")
    if any("\ue000" <= char <= "\uf8ff" for char in body):
        problems.append("題幹仍含 PDF 私用字元，瀏覽器無法可靠顯示")

    # Structured stem checks if present
    if "stem" in q:
        stem = str(q.get("stem") or "").strip()
        if not stem:
            problems.append("題幹為空")
        elif len(stem) < 5 and not any(tag in stem for tag in ("如圖", "如右圖", "附圖")):
            problems.append("題幹過短（不足5字）")
        elif re.fullmatch(r"[\d０-９A-Ja-j.．、,，:：;；()（）\[\]\-–—/\s]+", stem):
            problems.append("題幹僅有題號或標點符號")
        if any(marker in stem for marker in ANSWER_MARKERS):
            problems.append("題幹混入答案／詳解標記")
        if ANSWER_SNIPPET.search(stem):
            problems.append("題幹疑似只有答案選項與解析，不是原始問題")

    if kind in ("single", "multiple") or q.get("question_type") in ("單選題", "多選題", "選擇題"):
        if len(options) < 2 and not ("option_a" in q and q.get("option_a") and q.get("option_b")):
            problems.append("選擇題沒有足夠選項")
        # Most imported papers use A-E / 1-5 labels in the body.  Some
        # native questions (notably APCS) instead store the complete option
        # wording in `options`, which the API sends to the UI verbatim.  Do
        # not force the latter into fake A-E labels, but do require labelled
        # paper questions to agree exactly with their serialized options.
        labelled_options = all(re.fullmatch(r"[A-E1-5]", value, re.I) for value in options)
        if labelled_options:
            if not labels:
                problems.append("選擇題題幹缺少可讀取的選項標記")
            elif labels != {value.upper() for value in options}:
                problems.append("題幹選項與 options 欄位不一致")
        if grading == "auto":
            if not correct:
                problems.append("自動判分選擇題缺少 correct")
            elif not set(correct).issubset(set(options)):
                problems.append("correct 不在 options 中")
        elif grading != "record":
            problems.append(f"選擇題 grading={grading!r} 無法正確處理")

        # Structured options completeness check
        if "option_a" in q or "option_b" in q:
            opt_a = str(q.get("option_a") or "").strip()
            opt_b = str(q.get("option_b") or "").strip()
            if not opt_a or not opt_b:
                problems.append("選擇題缺少選項 A 或 B")
            if len(options) >= 4:
                opt_c = str(q.get("option_c") or "").strip()
                opt_d = str(q.get("option_d") or "").strip()
                if not opt_c or not opt_d:
                    problems.append("選擇題缺少選項 C 或 D")
            if len(options) == 5:
                opt_e = str(q.get("option_e") or "").strip()
                if not opt_e:
                    problems.append("選擇題缺少選項 E")
    elif kind == "written":
        if options:
            problems.append("非選題卻帶有選項，可能分類錯誤")
        if len(labels) >= 3:
            problems.append("題幹明顯含完整選項但 kind=written，可能被誤判為非選題")
    else:
        problems.append(f"未知 kind={kind!r}")

    if any(cue in body for cue in CONTEXT_CUES):
        # A reference to a passage needs substantial context *before* the
        # numbered prompt.  Mere overall length is not enough: a long list of
        # choices otherwise masks the missing article.
        prompt = re.search(r"(?m)^\s*(?:第\s*)?\d{1,3}\s*[.．、]", body)
        context = body[:prompt.start()] if prompt else ""
        if len(compact(context)) < 80:
            problems.append("題目引用前文但找不到足夠的共用文章")

    return problems


def audit_db(db_path: Path) -> dict:
    conn = sqlite3.connect(db_path)
    conn.row_factory = sqlite3.Row
    try:
        return audit_connection(conn, db_path)
    finally:
        conn.close()


def audit_connection(conn, db_path):
    """Audit the caller's transaction, including changes not yet committed."""
    rows = conn.execute(
        "SELECT id, source_id, status, content FROM question_versions WHERE active=1 ORDER BY source_id"
    ).fetchall()
    failures = []
    subjects = Counter()
    origins = Counter()
    grading = Counter()
    text_statuses = Counter()
    subject_stats: dict[str, Counter] = {}
    for row in rows:
        q = json.loads(row["content"])
        subjects[q.get("subject", "?")] += 1
        origins[q.get("text_origin", "unknown")] += 1
        grading[q.get("grading", "legacy")] += 1
        text_statuses[q.get("text_status", "unknown")] += 1
        stats = subject_stats.setdefault(q.get("subject", "?"), Counter())
        stats["total"] += 1
        stats[row["status"]] += 1
        stats[f"kind:{q.get('kind', 'unknown')}"] += 1
        stats[f"grading:{q.get('grading', 'legacy')}"] += 1
        stats[f"text_origin:{q.get('text_origin', 'unknown')}"] += 1
        stats[f"text_status:{q.get('text_status', 'unknown')}"] += 1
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
        "subject_statistics": {subject: dict(values) for subject, values in sorted(subject_stats.items())},
        "text_origins": dict(origins),
        "text_statuses": dict(text_statuses),
        "grading": dict(grading),
        "disabled_unreliable_text": sum(
            row["status"] != "ready" and json.loads(row["content"]).get("text_status") == "image_fallback"
            for row in rows
        ),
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
