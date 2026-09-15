"""Extract canonical question text before the catalog is imported into SQLite.

The Study API stores every catalog question as a versioned JSON document in
question_versions.content. This post-processing step makes `body` the canonical
question text instead of a generic "see the image" instruction whenever the source
contains usable text.

Priority:
1. reviewed PDF crop rectangles (`crop_rects`) for Mathematics A / Physics / Chemistry;
2. trustworthy per-question Markdown already present in `body`;
3. a question-sized text segment from the located source PDF page;
4. existing body + image fallback when the text is unusable (figures/equations).

Images are deliberately retained as a visual fallback. Answer/detail pages are
never used as a source of question text.
"""
from __future__ import annotations

import argparse
import json
import re
from pathlib import Path

import fitz

ROOT = Path(__file__).resolve().parents[1]
CATALOG = ROOT / "data" / "catalog.json"
PDF_DIR = Path("高二歷屆md版/原始PDF")

ANSWER_MARKERS = ("參考答案", "試題答案", "試題詳解", "簡答對照表")
GENERIC_PROMPTS = (
    "請依原題作答",
    "請依下方原卷作答",
    "來源逐題文字不完整",
    "來源文字不完整",
    "請作答第",
    "本次作答",
    "共用題幹如下",
    "本次只回答",
)


def clean_text(value: str) -> str:
    """Normalize extracted text without trying to rewrite mathematical content."""
    value = value.replace("\x00", "").replace("\u00ad", "")
    value = value.replace("\r\n", "\n").replace("\r", "\n")
    lines = []
    for raw in value.splitlines():
        line = raw.replace("\u3000", " ").strip()
        line = re.sub(r"[ \t]+", " ", line)
        if line:
            lines.append(line)
    return "\n".join(lines).strip()


def contains_answer_material(text: str) -> bool:
    """Detect answer/detail blocks without rejecting normal uses of the word 答案."""
    if any(marker in text for marker in ANSWER_MARKERS):
        return True
    return bool(re.search(r"(?m)^\s*正確答案\s*[:：]", text))


def usable_question_text(value: str) -> bool:
    text = clean_text(value)
    if len(re.sub(r"\s+", "", text)) < 12:
        return False
    if re.fullmatch(r"[\s\d０-９A-Ja-j.．、,，:：;；()（）\[\]\-–—/]+", text):
        return False
    if contains_answer_material(text):
        return False
    return True


def body_is_generic(body: str) -> bool:
    text = clean_text(body)
    return not usable_question_text(text) or any(marker in text for marker in GENERIC_PROMPTS)


def answer_pages(doc) -> set[int]:
    pages = {
        index
        for index, page in enumerate(doc)
        if re.search(r"參考答案|試題答案|試題詳解|答案與解析|\b簡答\b", page.get_text())
    }
    return pages or {len(doc) - 1}


def rect_text(doc, rects: list[list[float]] | list[tuple]) -> str:
    parts = []
    for page_number, x0, y0, x1, y1 in rects:
        page_index = int(page_number) - 1
        if not 0 <= page_index < len(doc):
            continue
        page = doc[page_index]
        rect = fitz.Rect(float(x0), float(y0), float(x1), float(y1)) & page.rect
        if rect.is_empty:
            continue
        parts.append(page.get_text("text", clip=rect, sort=True))
    return clean_text("\n".join(parts))


def _anchor_pattern(number: str) -> re.Pattern | None:
    token = number.strip()
    if re.fullmatch(r"\d{1,3}", token):
        return re.compile(rf"(?m)^\s*[（(]?{re.escape(token)}\s*[.．、）)]\s*")
    if re.fullmatch(r"[A-J]", token, re.I):
        return re.compile(rf"(?m)^\s*{re.escape(token)}\s*[.．、）)]\s*", re.I)
    return None


def page_question_text(page_text: str, number: str) -> str:
    """Extract one numbered question from a page's sorted text."""
    text = clean_text(page_text)
    anchor = _anchor_pattern(number)
    if not anchor:
        return ""
    start = anchor.search(text)
    if not start:
        return ""

    tail = text[start.start():]
    current = number.upper()
    next_anchor = re.compile(r"(?m)^\s*[（(]?(\d{1,3}|[A-J])\s*[.．、）)]\s*", re.I)
    for match in next_anchor.finditer(tail, max(1, start.end() - start.start())):
        if match.group(1).upper() != current:
            tail = tail[:match.start()]
            break
    return clean_text(tail)


def locate_pdf(source_root: Path, question: dict) -> Path | None:
    name = str(question.get("source", "")).strip().strip("`")
    if not name.lower().endswith(".pdf"):
        return None
    candidate = source_root / PDF_DIR / Path(name).name
    return candidate if candidate.exists() else None


def open_pdf(pdf: Path, opened: dict[Path, fitz.Document]):
    doc = opened.get(pdf)
    if doc is None:
        doc = fitz.open(pdf)
        opened[pdf] = doc
    return doc


def extract_from_reviewed_crops(doc, question: dict) -> str:
    rects = question.get("crop_rects") or []
    if not rects:
        return ""
    blocked = answer_pages(doc)
    if any(int(rect[0]) - 1 in blocked for rect in rects):
        return ""
    text = rect_text(doc, rects)
    return text if usable_question_text(text) else ""


def extract_from_question_page(doc, question: dict) -> str:
    blocked = answer_pages(doc)
    page_number = int(question.get("page") or 0)
    page_index = page_number - 1
    if not (0 <= page_index < len(doc)) or page_index in blocked:
        return ""
    text = page_question_text(
        doc[page_index].get_text("text", sort=True),
        str(question.get("number", "")),
    )
    return text if usable_question_text(text) else ""


def enrich_question(source_root: Path, question: dict, opened: dict[Path, fitz.Document]) -> bool:
    """Mutate one catalog question; return True when canonical body changed."""
    body = clean_text(str(question.get("body", "")))
    question["body"] = body
    pdf = locate_pdf(source_root, question)

    # Reviewed crop coordinates are the most precise segmentation available and
    # should produce the stored text for math/science whenever PDF text is usable.
    if pdf and question.get("crop_rects"):
        doc = open_pdf(pdf, opened)
        extracted = extract_from_reviewed_crops(doc, question)
        if extracted:
            question["body"] = extracted
            question["text_origin"] = "pdf_crop"
            question["text_status"] = "usable"
            return extracted != body

    # Good per-question Markdown is already structured more cleanly than page text.
    if not body_is_generic(body):
        question["text_origin"] = question.get("text_origin") or "structured_source"
        question["text_status"] = "usable"
        return False

    # Incomplete Markdown (for example "66. 67. 68. 69.") is recovered from the
    # located question page, while answer/detail pages remain forbidden.
    if pdf:
        doc = open_pdf(pdf, opened)
        extracted = extract_from_question_page(doc, question)
        if extracted:
            question["body"] = extracted
            question["text_origin"] = "pdf_question_segment"
            question["text_status"] = "usable"
            return extracted != body

    question["text_origin"] = question.get("text_origin") or "existing_body"
    question["text_status"] = "image_fallback"
    return False


def enrich_catalog(source_root: Path, catalog_path: Path = CATALOG) -> dict:
    catalog = json.loads(catalog_path.read_text())
    opened: dict[Path, fitz.Document] = {}
    changed = 0
    usable = 0
    fallback = 0
    origins: dict[str, int] = {}
    try:
        for question in catalog.get("questions", []):
            changed += int(enrich_question(source_root, question, opened))
            status = question.get("text_status", "")
            usable += int(status == "usable")
            fallback += int(status != "usable")
            origin = question.get("text_origin", "unknown")
            origins[origin] = origins.get(origin, 0) + 1
    finally:
        for doc in opened.values():
            doc.close()

    catalog["question_text"] = {
        "strategy": "reviewed PDF crop -> structured source -> PDF question segment -> image fallback",
        "usable": usable,
        "image_fallback": fallback,
        "changed_bodies": changed,
        "origins": origins,
    }
    catalog_path.write_text(json.dumps(catalog, ensure_ascii=False, indent=2))
    return catalog["question_text"]


def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument("--source", type=Path, default=Path("/home/ubuntu/study-source"))
    parser.add_argument("--catalog", type=Path, default=CATALOG)
    args = parser.parse_args()
    report = enrich_catalog(args.source, args.catalog)
    print(json.dumps(report, ensure_ascii=False, indent=2))


if __name__ == "__main__":
    main()
