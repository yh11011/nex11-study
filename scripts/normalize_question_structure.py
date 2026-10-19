"""Normalize structured question bodies before they are imported into SQLite.

The source repository contains two recurring defects that cannot be detected by
simple "is this text non-empty?" checks:

* some choice questions have no supplied answer key, so an answer-driven importer
  incorrectly labels them as written questions;
* shared reading passages are occasionally appended to the *preceding* Markdown
  file (for example question 14 contains the passage for questions 15-16).

This pass repairs those structural issues in data/catalog.json. It never invents
an answer. Choice questions without a known key remain answerable and are marked
`grading=record`, which means the submitted choice is saved but not auto-graded.
"""
from __future__ import annotations

import argparse
import json
import re
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
CATALOG = ROOT / "data" / "catalog.json"
MD_SUBJECTS = {
    "國語文": "chinese",
    "英語文": "english",
    "數學": "math",
    "物理": "physics",
    "化學": "chemistry",
    "地科": "earth-science",
    "歷史": "history",
    "地理": "geography",
    "公民": "civics",
}


def plain(value: str) -> str:
    value = re.sub(r"\[([^]]+)\]\([^)]*\)", r"\1", value)
    return value.replace("`", "").strip()


def section(text: str, heading: str) -> str:
    match = re.search(rf"^## {re.escape(heading)}\s*$\n(.*?)(?=\n---|\n## |\Z)", text, re.M | re.S)
    return match.group(1).strip() if match else ""


def context(text: str) -> str:
    match = re.search(r"^### 【題組情境 / 題幹說明】\s*$\n(.*?)(?=\n---|\n## 題目內容)", text, re.M | re.S)
    return match.group(1).strip() if match else ""


def metadata(text: str, name: str, fallback: str = "") -> str:
    match = re.search(rf"^- \*\*{re.escape(name)}\*\*：(.*)$", text, re.M)
    return plain(match.group(1)) if match else fallback


def question_number(path: Path, text: str) -> str:
    match = re.search(r"第([^_]+?)題", path.stem)
    return plain(metadata(text, "題號", match.group(1) if match else path.stem)).removeprefix("第").removesuffix("題")


def source_id(slug: str, path: Path, text: str, exam_folder: str = "") -> str:
    number = question_number(path, text)
    prefix = path.stem.split("_第", 1)[0]
    part_suffix = "-2" if path.stem.endswith("_2") else ""
    year = int(path.parent.name[:3])
    if not exam_folder:
        exam_folder = path.parent.parent.name
    m = re.match(r"(\d)-高二([上下])_第(\d)次段考", exam_folder)
    sem = m.group(1) if m else "1"
    ex = m.group(3) if m else "1"
    if exam_folder == "1-高二上_第1次段考" and slug in ("chinese", "english", "earth-science", "history", "civics"):
        return f"{slug}-{year}-{prefix}-{number}{part_suffix}"
    return f"{slug}-{year}{sem}{ex}-{prefix}-{number}{part_suffix}"


def normalize_body(body: str) -> str:
    body = body.replace("\r\n", "\n").replace("\r", "\n").strip()
    return re.sub(r"\n{3,}", "\n\n", body)


# The shared passage starts at the marker and belongs to the numbered range that
# follows, not to the question whose file happens to contain it.
SHARED_RANGE = re.compile(
    r"^(第\s*(\d{1,3})\s*(?:[-－–—~～]|至|到)\s*(\d{1,3})\s*(?:題)?[^\n]{0,50}(?:閱讀題組|題組|閱讀)[^\n]*)(?:\n|$)",
    re.M | re.I,
)


def split_trailing_shared_context(body: str) -> tuple[str, dict[int, str]]:
    """Return (owner question body, {target question number: shared context})."""
    body = normalize_body(body)
    matches = list(SHARED_RANGE.finditer(body))
    if not matches:
        return body, {}
    match = matches[-1]
    start, end = int(match.group(2)), int(match.group(3))
    if start > end or end - start > 20:
        return body, {}
    shared = normalize_body(body[match.start():])
    owner = normalize_body(body[:match.start()])
    return owner, {number: shared for number in range(start, end + 1)}


def option_labels(body: str) -> list[str]:
    alpha_pattern = re.compile(r"^\s*(?:[（(]([A-E])[）)]|([A-E])[.．、])\s*", re.M | re.I)
    labels: list[str] = []
    for match in alpha_pattern.finditer(body):
        value = (match.group(1) or match.group(2)).upper()
        if value not in labels:
            labels.append(value)
    if len(labels) >= 2:
        return labels

    digit_pattern = re.compile(r"^\s*(?:[（(]([1-5])[）)]|([1-5])[.．、])\s*", re.M)
    labels = []
    for match in digit_pattern.finditer(body):
        value = match.group(1) or match.group(2)
        if value not in labels:
            labels.append(value)
    return labels if len(labels) >= 2 else []


def infer_kind(path: Path, text: str, body: str, current: str) -> tuple[str, list[str]]:
    label = path.name + " " + metadata(text, "大題")
    options = option_labels(body)
    if "多重" in label or "多選" in label:
        return "multiple", options or list("ABCDE")
    if "單選" in label or "單一選擇" in label:
        return "single", options or list("ABCDE")
    if len(options) >= 3:
        return ("multiple" if current == "multiple" else "single"), options
    return current, options


def collect_source_records(source_root: Path) -> dict[str, dict]:
    records: dict[str, dict] = {}
    for subject, slug in MD_SUBJECTS.items():
        sub_dir = source_root / "高二歷屆md版" / subject
        if not sub_dir.exists():
            continue
        for exam_dir in sorted(d for d in sub_dir.glob("*段考*") if d.is_dir()):
            for year_dir in sorted(exam_dir.glob("*學年度")):
                pending_shared: dict[int, str] = {}
                year_records = []
                for path in sorted(year_dir.glob("*.md")):
                    if "_第" not in path.stem:
                        continue
                    text = path.read_text(errors="replace")
                    number = question_number(path, text)
                    sid = source_id(slug, path, text, exam_dir.name)
                    question = section(text, "題目內容")
                    stem = context(text)
                    body = normalize_body((stem + "\n\n" + question).strip() if stem else question)
                    body, discovered = split_trailing_shared_context(body)
                    pending_shared.update(discovered)
                    year_records.append((path, text, number, sid, body))
                for path, text, number, sid, body in year_records:
                    try:
                        numeric = int(number)
                    except ValueError:
                        numeric = -1
                    records[sid] = {
                        "path": path,
                        "text": text,
                        "body": body,
                        "shared": pending_shared.get(numeric, ""),
                    }
    return records


def normalize_catalog(source_root: Path, catalog_path: Path = CATALOG) -> dict:
    catalog = json.loads(catalog_path.read_text())
    records = collect_source_records(source_root)
    repaired_context = 0
    repaired_kind = 0
    ungraded_choices = 0
    touched = 0

    for question in catalog.get("questions", []):
        record = records.get(question.get("source_id", ""))
        if record:
            body = record["body"] or question.get("body", "")
            if record["shared"] and record["shared"] not in body:
                body = normalize_body(record["shared"] + "\n\n" + body)
                repaired_context += 1
            if body and body != question.get("body"):
                question["body"] = body
                touched += 1

            old_kind = question.get("kind", "written")
            kind, detected_options = infer_kind(record["path"], record["text"], question.get("body", ""), old_kind)
            if kind != old_kind:
                question["kind"] = kind
                repaired_kind += 1
            if kind in ("single", "multiple"):
                if detected_options:
                    question["options"] = detected_options
                elif not question.get("options"):
                    question["options"] = list("ABCDE")

        kind = question.get("kind", "written")
        correct = list(question.get("correct") or [])
        if kind in ("single", "multiple"):
            if correct:
                question["grading"] = "auto"
            else:
                question["grading"] = "record"
                question["answer"] = "此題目前沒有可靠的標準答案；作答會保存，但不自動判定對錯。"
                ungraded_choices += 1
        else:
            question["grading"] = "self"

    summary = {
        "source_records": len(records),
        "bodies_changed": touched,
        "shared_context_repairs": repaired_context,
        "question_type_repairs": repaired_kind,
        "choice_questions_without_key": ungraded_choices,
    }
    catalog["question_structure"] = summary
    catalog_path.write_text(json.dumps(catalog, ensure_ascii=False, indent=2))
    return summary


def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument("--source", type=Path, default=Path("/home/ubuntu/study-source"))
    parser.add_argument("--catalog", type=Path, default=CATALOG)
    args = parser.parse_args()
    print(json.dumps(normalize_catalog(args.source, args.catalog), ensure_ascii=False, indent=2))


if __name__ == "__main__":
    main()
