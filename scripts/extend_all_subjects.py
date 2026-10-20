"""Add every Markdown-backed 高二 term exam represented by the source repository.

The source's per-question Markdown is used when it is complete enough to be trusted.
If a Markdown question is empty, only contains numbering, or contains answer-key
material, the original PDF question page becomes the canonical prompt instead.
Answer/detail pages are never eligible as question images.

When an answer is absent, the item becomes a written/self-assessed question and the
original answer/detail page is revealed only after submission. No answer is invented.
Math B, which is absent from the Markdown tree, is represented by each numbered
answer slot from its PDFs with original-page images.
"""
import argparse
import hashlib
import json
import re
import subprocess
from pathlib import Path

import fitz

ROOT = Path(__file__).resolve().parents[1]
OUT = ROOT / "data"
PDF_DIR = Path("高二歷屆md版/原始PDF")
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
SUBJECT_DISPLAY = {
    "數學": "數學 A",
}
ANSWER_PLACEHOLDERS = ("未附", "詳見", "待確認", "無簡答")
ANSWER_MARKERS = ("參考答案", "試題答案", "試題詳解", "簡答對照表", "正確答案")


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


def answer_is_missing(raw: str) -> bool:
    raw = plain(raw)
    return not raw or any(word in raw for word in ANSWER_PLACEHOLDERS)


def question_body_issue(body: str) -> str:
    """Return a safety reason when Markdown is not trustworthy as a question prompt."""
    body = body.strip()
    if not body:
        return "題目文字為空"
    if re.fullmatch(r"[\s\d０-９.．、,，:：;；()（）\[\]\-–—/]+", body):
        return "題目內容只有題號或標點"
    if any(marker in body for marker in ANSWER_MARKERS):
        return "題目區混入答案或詳解標記"
    if "<details" in body.lower() or "</details>" in body.lower():
        return "題目區混入答案展開區塊"
    return ""


def strip_trailing_leaked_choice(body: str) -> str:
    """Remove the common source defect where a choice key is appended after the prompt."""
    return re.sub(
        r"([。．!?！？])\s*(?:答案\s*[:：]?\s*)?[A-E]{1,5}\s*$",
        r"\1",
        body,
        flags=re.I,
    ).rstrip()


def render_page(doc, page_index: int, prefix: str, commit: str) -> str:
    digest = hashlib.sha256(f"{commit}:{prefix}:{page_index}".encode()).hexdigest()[:16]
    name = f"{prefix}-p{page_index + 1}-{digest}.png"
    target = OUT / "rendered" / name
    if not target.exists():
        doc[page_index].get_pixmap(matrix=fitz.Matrix(1.55, 1.55), alpha=False).save(target)
    return name


def likely_page(doc, pages: list[str], body: str, number: str, forbidden_pages=None) -> int:
    """Locate a question only on pages that are not answer/detail pages."""
    forbidden = set(forbidden_pages or [])
    safe_pages = [index for index in range(len(doc)) if index not in forbidden]
    if not safe_pages:
        safe_pages = list(range(len(doc)))

    normalized = lambda s: re.sub(r"\s+", "", s).replace("　", "")
    body_lines = [normalized(line) for line in body.splitlines() if len(normalized(line)) >= 12]
    for needle in body_lines[:8]:
        probe = needle[:28]
        for index in safe_pages:
            if probe and probe in pages[index]:
                return index

    anchor = re.compile(rf"(?:^|\n)\s*[（(]?{re.escape(number)}[.、）)]")
    for index in safe_pages:
        if anchor.search(doc[index].get_text()):
            return index
    return safe_pages[0]


def answer_pages(doc) -> list[int]:
    found = [i for i, page in enumerate(doc) if re.search(r"參考答案|試題答案|試題詳解|\b簡答\b", page.get_text())]
    if found:
        return found
    if len(doc) > 1:
        return [len(doc) - 1]
    return []


def normalized_answer(raw: str, body: str, filename: str):
    """Normalize only explicit answer metadata; never infer an answer from question text."""
    raw = plain(raw)
    missing = answer_is_missing(raw)
    if missing:
        raw = ""
    compact = re.sub(r"[()（）\s、,，]", "", raw.upper())
    if re.fullmatch(r"[A-E]", compact):
        return "single", [compact], f"正確選項：{compact}"
    if re.fullmatch(r"[A-E]{2,5}", compact) and ("多選" in filename or "多重" in filename):
        return "multiple", list(compact), "正確選項：" + "、".join(compact)
    digit_choices = re.findall(r"[（(]([1-5])[）)]", raw)
    if digit_choices:
        kind = "multiple" if len(digit_choices) > 1 or "多選" in filename else "single"
        return kind, digit_choices, "正確選項：" + "、".join(digit_choices)
    if raw and not missing:
        return "written", [], raw
    return "written", [], "請依原卷參考答案／詳解圖片核對。"


def add_markdown_questions(source: Path, catalog: dict, commit: str):
    additions = []
    inventories = []
    existing_ids = {q["source_id"] for q in catalog["questions"]}
    opened_docs = {}
    doc_apages = {}
    doc_texts = {}
    doc_hashes = {}

    def get_doc(pdf_path: Path):
        if pdf_path not in opened_docs:
            doc = fitz.open(pdf_path)
            opened_docs[pdf_path] = doc
            doc_apages[pdf_path] = answer_pages(doc)
            doc_texts[pdf_path] = [re.sub(r"\s+", "", page.get_text()).replace("　", "") for page in doc]
            doc_hashes[pdf_path] = hashlib.sha256(pdf_path.read_bytes()).hexdigest()
        return opened_docs[pdf_path], doc_apages[pdf_path], doc_texts[pdf_path], doc_hashes[pdf_path]

    for subject, slug in MD_SUBJECTS.items():
        cat_subject = SUBJECT_DISPLAY.get(subject, subject)
        sub_dir = source / "高二歷屆md版" / subject
        if not sub_dir.exists():
            continue
        for exam_dir in sorted(d for d in sub_dir.glob("*段考*") if d.is_dir()):
            m_ex = re.match(r"(\d)-高二([上下])_第(\d)次段考", exam_dir.name)
            sem = m_ex.group(1) if m_ex else "1"
            ex = m_ex.group(3) if m_ex else "1"
            is_first_exam = (exam_dir.name == "1-高二上_第1次段考")
            for year_dir in sorted(exam_dir.glob("*學年度")):
                year = int(year_dir.name[:3])
                files = sorted(year_dir.glob("*.md"))
                if not files:
                    continue
                paper_key = f"{slug}-{year}" if is_first_exam else f"{slug}-{year}{sem}{ex}"
                paper_questions_count = 0
                sample_pdf_name = ""
                sample_doc_pages = 0
                sample_apages = []
                for path in files:
                    if "_第" not in path.stem:
                        continue
                    text = path.read_text(errors="replace")
                    match = re.search(r"第([^_]+?)題", path.stem)
                    number = plain(metadata(text, "題號", match.group(1) if match else path.stem)).removeprefix("第").removesuffix("題")
                    prefix = path.stem.split("_第", 1)[0]
                    part_suffix = "-2" if path.stem.endswith("_2") else ""
                    if is_first_exam and slug in ("chinese", "english", "earth-science", "history", "civics"):
                        source_id = f"{slug}-{year}-{prefix}-{number}{part_suffix}"
                    else:
                        source_id = f"{slug}-{year}{sem}{ex}-{prefix}-{number}{part_suffix}"

                    if source_id in existing_ids:
                        continue

                    question = section(text, "題目內容")
                    stem = context(text)
                    body = (stem + "\n\n" + question).strip() if stem else question
                    body = re.sub(r"\n{3,}", "\n\n", body)
                    raw_answer = metadata(text, "正確答案")
                    missing_answer = answer_is_missing(raw_answer)
                    if missing_answer:
                        body = strip_trailing_leaked_choice(body)
                    kind, correct, answer = normalized_answer(raw_answer, body, path.name)
                    options = list("ABCDE" if correct and correct[0].isalpha() else "12345") if kind in ("single", "multiple") else []

                    src_filename = metadata(text, "來源檔案")
                    pdf_candidates = sorted((source / PDF_DIR).glob(f"「{year}{sem}{ex}{subject}高二*.pdf」的副本.pdf"))
                    if subject == "公民":
                        pdf_candidates = sorted((source / PDF_DIR).glob(f"「{year}{sem}{ex}公民高二*.pdf」的副本.pdf"))
                    elif subject == "數學":
                        pdf_candidates = sorted((source / PDF_DIR).glob(f"「{year}{sem}{ex}數學高二數A.pdf」的副本.pdf"))
                    pdf = (source / PDF_DIR / src_filename) if src_filename and (source / PDF_DIR / src_filename).is_file() else (pdf_candidates[0] if pdf_candidates else None)
                    doc = apages = page_texts = None
                    source_hash = ""
                    if pdf and pdf.is_file():
                        doc, apages, page_texts, source_hash = get_doc(pdf)
                        sample_pdf_name = pdf.name
                        sample_doc_pages = len(doc)
                        sample_apages = apages

                    page = likely_page(doc, page_texts, body, number, apages) if doc else 0
                    body_issue = question_body_issue(body)
                    status = "ready"
                    issue = ""
                    if body_issue:
                        if doc:
                            body = f"來源逐題文字不完整，請依下方原卷作答第 {number} 題。"
                            issue = f"{body_issue}；已改用原卷第 {page + 1} 頁作為題目。"
                        else:
                            body = f"第 {number} 題來源文字不完整，且目前缺少可核對的原卷頁面。"
                            status = "disputed"
                            issue = body_issue

                    prefix_label = f"{slug}-{year}" if (is_first_exam and slug in ("chinese", "english", "earth-science", "history", "civics")) else f"{slug}-{year}{sem}{ex}"
                    images = [render_page(doc, page, f"{prefix_label}-question", commit)] if doc and bool(re.search(r"右[圖表]|下[圖表]|如圖|附圖|圖片|picture|figure|chart|table", body, re.I)) else []
                    answer_images = [render_page(doc, p, f"{prefix_label}-answer", commit) for p in apages] if doc and apages and kind == "written" and answer.startswith("請依原卷") else []
                    source_name = metadata(text, "來源檔案", pdf.name if pdf else path.name)
                    review_content = "來源逐題 Markdown；圖表題附原卷頁"
                    if body_issue and doc:
                        review_content = "來源逐題文字不完整；已回退到原卷題目頁，答案頁已排除"
                    additions.append({
                        "source_id": source_id,
                        "subject": cat_subject,
                        "year": year,
                        "number": number,
                        "kind": kind,
                        "concept": metadata(text, "知識點", metadata(text, "核心單元", "綜合能力")),
                        "answer": answer,
                        "correct": correct,
                        "options": options,
                        "body": body or "請依原題作答。",
                        "images": images,
                        "answer_images": answer_images,
                        "page": page + 1,
                        "source": source_name,
                        "source_commit": commit,
                        "source_sha256": source_hash or hashlib.sha256(path.read_bytes()).hexdigest(),
                        "answer_page": [p + 1 for p in (apages or [])],
                        "status": status,
                        "issue": issue,
                        "review": {"content": review_content, "answer": "明列答案採規則判分；其餘提交後看原卷詳解自評", "concept": "沿用來源 108 課綱標註"},
                    })
                    existing_ids.add(source_id)
                    paper_questions_count += 1
                if paper_questions_count > 0:
                    inventories.append({"paper": paper_key, "source": sample_pdf_name or "Markdown", "pdf_pages": sample_doc_pages,
                                        "answer_page": [p + 1 for p in sample_apages], "questions": paper_questions_count})
    for d in opened_docs.values():
        d.close()
    catalog["questions"].extend(additions)
    catalog["papers"].extend(inventories)


MATH_B = {
    112: [("1", "multiple", "135", 0), ("2", "multiple", "15", 0), ("3", "multiple", "145", 0)]
         + [(str(i), "written", "", 0 if i <= 3 else 1) for i in range(1, 11)]
         + [("11-1", "written", "", 1), ("11-2", "single", "2", 1)],
    113: [(c, "written", "", 0) for c in "ABCDEFGHIJKLMNOPQRST"]
         + [("計算甲", "written", "", 0), ("計算乙", "written", "", 0)]
         + [("1", "single", "1", 1), ("2", "single", "4", 1), ("3", "single", "3", 1), ("4", "single", "5", 1),
            ("5", "multiple", "24", 1), ("6", "multiple", "1234", 1)]
         + [(c, "written", "", 2) for c in "ABCDEF"],
    114: [("1", "single", "5", 0), ("2", "single", "1", 0), ("3", "single", "4", 0), ("4", "single", "3", 0),
          ("5", "multiple", "14", 0), ("6", "multiple", "345", 0), ("7", "multiple", "13", 0)]
         + [(c, "written", "", 0 if c == "A" else 1) for c in "ABCDEFGHIJKL"]
         + [("作圖", "written", "", 2)],
}


def add_math_b(source: Path, catalog: dict, commit: str):
    existing_ids = {q["source_id"] for q in catalog["questions"]}
    for year, items in MATH_B.items():
        pdf = source / PDF_DIR / f"「{year}11數學高二數B.pdf」的副本.pdf"
        doc = fitz.open(pdf)
        answer_indexes = answer_pages(doc)
        question_pages = [i for i in range(len(doc)) if i not in set(answer_indexes)]
        if not question_pages:
            raise RuntimeError(f"math-b-{year}: no question pages after excluding answer pages")
        answer_images = [render_page(doc, p, f"math-b-{year}-answer", commit) for p in answer_indexes]
        for index, (number, kind, key, page_slot) in enumerate(items, 1):
            if f"math-b-{year}-{index:02d}-{number}" in existing_ids:
                continue
            correct = list(key)
            page_index = question_pages[min(page_slot, len(question_pages) - 1)]
            catalog["questions"].append({
                "source_id": f"math-b-{year}-{index:02d}-{number}", "subject": "數學 B", "year": year, "number": number,
                "kind": kind, "concept": "三角函數", "answer": ("正確選項：" + "、".join(correct)) if correct else "請依原卷簡答／詳解圖片核對。",
                "correct": correct, "options": list("12345") if kind in ("single", "multiple") else [],
                "body": f"請依下方原卷作答「{number}」題；頁面中其他題目僅供定位。",
                "images": [render_page(doc, page_index, f"math-b-{year}-question", commit)],
                "answer_images": answer_images if kind == "written" else [], "page": page_index + 1, "source": pdf.name,
                "source_commit": commit, "source_sha256": hashlib.sha256(pdf.read_bytes()).hexdigest(),
                "answer_page": [p + 1 for p in answer_indexes], "status": "ready", "issue": "",
                "review": {"content": "原卷頁面（已排除答案／詳解頁）", "answer": "選擇題依簡答規則判分；填充與作圖提交後看原卷自評", "concept": "三角函數"},
            })
        catalog["papers"] = [p for p in catalog["papers"] if p.get("paper") != f"math-b-{year}"]
        catalog["papers"].append({"paper": f"math-b-{year}", "source": pdf.name, "pdf_pages": len(doc),
                                  "answer_page": [p + 1 for p in answer_indexes], "questions": len(items)})
        doc.close()


def main(source: Path):
    commit = subprocess.check_output(["git", "-C", source, "rev-parse", "HEAD"], text=True).strip()
    catalog = json.loads((OUT / "catalog.json").read_text())
    # The original reviewed questions are Mathematics A.
    for question in catalog["questions"]:
        if question["subject"] == "數學":
            question["subject"] = "數學 A"
    add_markdown_questions(source, catalog, commit)
    add_math_b(source, catalog, commit)
    ids = [q["source_id"] for q in catalog["questions"]]
    if len(ids) != len(set(ids)):
        duplicates = sorted({item for item in ids if ids.count(item) > 1})
        raise RuntimeError(f"Duplicate source IDs in expanded catalog: {duplicates}")
    catalog["scope"] = "高二全學年段考歷屆・所有來源科目"
    (OUT / "catalog.json").write_text(json.dumps(catalog, ensure_ascii=False, indent=2))
    counts = {}
    for q in catalog["questions"]:
        counts.setdefault(q["subject"], {"ready": 0, "auto": 0, "self": 0})
        counts[q["subject"]]["ready"] += q["status"] == "ready"
        counts[q["subject"]]["auto" if q["kind"] in ("single", "multiple") else "self"] += 1
    report = ["# Study 全科題庫核對報告", "", f"來源 commit：`{commit}`", "", "## 科目清冊", "",
              "| 科目 | 可練習 | 規則判分 | 提交後自評 |", "|---|---:|---:|---:|"]
    report += [f"| {s} | {v['ready']} | {v['auto']} | {v['self']} |" for s, v in counts.items()]
    report += ["", "## 判分原則", "", "原卷或逐題檔明列且能無歧義正規化的選擇題採規則判分；其餘題目不猜答案，提交後顯示原卷參考答案或詳解頁，由學生自評。逐題 Markdown 若只有題號、混入答案標記或內容不完整，會自動改用原卷題目頁；答案／詳解頁永遠不會作為作答題面。", "",
               "原始 PDF 與 Markdown 均未修改。原先兩題原卷疑義仍維持停用。", ""]
    (OUT / "ALL_SUBJECTS_REPORT.md").write_text("\n".join(report))
    print(json.dumps({"questions": len(catalog["questions"]), "subjects": counts}, ensure_ascii=False, indent=2))


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("--source", type=Path, default=Path("/home/ubuntu/study-source"))
    main(parser.parse_args().source)