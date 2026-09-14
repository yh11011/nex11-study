"""Add every 高二上第一次段考 subject represented by the source repository.

The source's per-question Markdown is used as the canonical segmentation.  When a
Markdown answer is absent, the item becomes a written/self-assessed question and
the original answer/detail page is revealed only after submission.  No answer is
invented.  Math B, which is absent from the Markdown tree, is represented by each
numbered answer slot from its PDFs with original-page images.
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
    "地科": "earth-science",
    "歷史": "history",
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


def render_page(doc, page_index: int, prefix: str, commit: str) -> str:
    digest = hashlib.sha256(f"{commit}:{prefix}:{page_index}".encode()).hexdigest()[:16]
    name = f"{prefix}-p{page_index + 1}-{digest}.png"
    target = OUT / "rendered" / name
    if not target.exists():
        doc[page_index].get_pixmap(matrix=fitz.Matrix(1.55, 1.55), alpha=False).save(target)
    return name


def likely_page(doc, pages: list[str], body: str, number: str) -> int:
    normalized = lambda s: re.sub(r"\s+", "", s).replace("　", "")
    body_lines = [normalized(line) for line in body.splitlines() if len(normalized(line)) >= 12]
    for needle in body_lines[:8]:
        probe = needle[:28]
        for index, page in enumerate(pages):
            if probe and probe in page:
                return index
    # Prefer a numbered anchor and never default to the final answer page.
    anchor = re.compile(rf"(?:^|\n)\s*[（(]?{re.escape(number)}[.、）)]")
    for index, page in enumerate(doc[:-1] or doc):
        if anchor.search(page.get_text()):
            return index
    return 0


def answer_pages(doc) -> list[int]:
    found = [i for i, page in enumerate(doc) if re.search(r"參考答案|試題答案|試題詳解|\b簡答\b", page.get_text())]
    return found or [len(doc) - 1]


def normalized_answer(raw: str, body: str, filename: str):
    raw = plain(raw)
    missing = any(word in raw for word in ("未附", "詳見", "待確認", "無簡答")) or not raw
    if missing:
        tail = re.search(r"(?:。|\s)([A-E]{1,5})\s*$", body)
        raw = tail.group(1) if tail else ""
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
    for subject, slug in MD_SUBJECTS.items():
        for year_dir in sorted((source / "高二歷屆md版" / subject / "1-高二上_第1次段考").glob("*學年度")):
            year = int(year_dir.name[:3])
            files = sorted(year_dir.glob("*.md"))
            if not files:
                continue
            pdf_candidates = sorted((source / PDF_DIR).glob(f"「{year}11{subject}高二*.pdf」的副本.pdf"))
            if subject == "公民":
                pdf_candidates = sorted((source / PDF_DIR).glob(f"「{year}11公民高二*.pdf」的副本.pdf"))
            pdf = pdf_candidates[0] if pdf_candidates else None
            doc = fitz.open(pdf) if pdf else None
            apages = answer_pages(doc) if doc else []
            page_texts = [re.sub(r"\s+", "", page.get_text()).replace("　", "") for page in doc] if doc else []
            source_hash = hashlib.sha256(pdf.read_bytes()).hexdigest() if pdf else ""
            answer_images = [render_page(doc, p, f"{slug}-{year}-answer", commit) for p in apages] if doc else []
            for path in files:
                text = path.read_text(errors="replace")
                match = re.search(r"第([^_]+?)題", path.stem)
                number = plain(metadata(text, "題號", match.group(1) if match else path.stem)).removeprefix("第").removesuffix("題")
                prefix = path.stem.split("_第", 1)[0]
                source_id = f"{slug}-{year}-{prefix}-{number}"
                question = section(text, "題目內容")
                stem = context(text)
                body = (stem + "\n\n" + question).strip() if stem else question
                body = re.sub(r"\n{3,}", "\n\n", body)
                raw_answer = metadata(text, "正確答案")
                kind, correct, answer = normalized_answer(raw_answer, body, path.name)
                if any(word in raw_answer for word in ("未附", "詳見", "待確認", "無簡答")) or not raw_answer:
                    leaked_key = re.search(r"([。．])([A-E]{1,5})\s*$", body)
                    if leaked_key and correct:
                        body = body[: leaked_key.start(2)].rstrip()
                options = list("ABCDE" if correct and correct[0].isalpha() else "12345") if kind in ("single", "multiple") else []
                page = likely_page(doc, page_texts, body, number) if doc else 0
                needs_original = bool(re.search(r"右[圖表]|下[圖表]|如圖|附圖|圖片|picture|figure|chart|table", body, re.I))
                images = [render_page(doc, page, f"{slug}-{year}-question", commit)] if doc and needs_original else []
                secure_answers = answer_images if kind == "written" and answer.startswith("請依原卷") else []
                source_name = metadata(text, "來源檔案", pdf.name if pdf else path.name)
                additions.append({
                    "source_id": source_id,
                    "subject": subject,
                    "year": year,
                    "number": number,
                    "kind": kind,
                    "concept": metadata(text, "知識點", metadata(text, "核心單元", "綜合能力")),
                    "answer": answer,
                    "correct": correct,
                    "options": options,
                    "body": body or "請依原題作答。",
                    "images": images,
                    "answer_images": secure_answers,
                    "page": page + 1,
                    "source": source_name,
                    "source_commit": commit,
                    "source_sha256": source_hash or hashlib.sha256(path.read_bytes()).hexdigest(),
                    "answer_page": [p + 1 for p in apages],
                    "status": "ready",
                    "issue": "",
                    "review": {"content": "來源逐題 Markdown；圖表題附原卷頁", "answer": "明列答案採規則判分；其餘提交後看原卷詳解自評", "concept": "沿用來源 108 課綱標註"},
                })
            inventories.append({"paper": f"{slug}-{year}", "source": pdf.name if pdf else "Markdown", "pdf_pages": len(doc) if doc else 0,
                                "answer_page": [p + 1 for p in apages], "questions": len(files)})
            if doc:
                doc.close()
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
    for year, items in MATH_B.items():
        pdf = source / PDF_DIR / f"「{year}11數學高二數B.pdf」的副本.pdf"
        doc = fitz.open(pdf)
        answer_indexes = answer_pages(doc)
        answer_images = [render_page(doc, p, f"math-b-{year}-answer", commit) for p in answer_indexes]
        for index, (number, kind, key, page) in enumerate(items, 1):
            correct = list(key)
            catalog["questions"].append({
                "source_id": f"math-b-{year}-{index:02d}-{number}", "subject": "數學 B", "year": year, "number": number,
                "kind": kind, "concept": "三角函數", "answer": ("正確選項：" + "、".join(correct)) if correct else "請依原卷簡答／詳解圖片核對。",
                "correct": correct, "options": list("12345") if kind in ("single", "multiple") else [],
                "body": f"請依下方原卷作答「{number}」題；頁面中其他題目僅供定位。",
                "images": [render_page(doc, min(page, len(doc) - 1), f"math-b-{year}-question", commit)],
                "answer_images": answer_images if kind == "written" else [], "page": page + 1, "source": pdf.name,
                "source_commit": commit, "source_sha256": hashlib.sha256(pdf.read_bytes()).hexdigest(),
                "answer_page": [p + 1 for p in answer_indexes], "status": "ready", "issue": "",
                "review": {"content": "原卷頁面", "answer": "選擇題依簡答規則判分；填充與作圖提交後看原卷自評", "concept": "三角函數"},
            })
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
    catalog["scope"] = "高二上學期第一次段考・所有來源科目"
    (OUT / "catalog.json").write_text(json.dumps(catalog, ensure_ascii=False, indent=2))
    counts = {}
    for q in catalog["questions"]:
        counts.setdefault(q["subject"], {"ready": 0, "auto": 0, "self": 0})
        counts[q["subject"]]["ready"] += q["status"] == "ready"
        counts[q["subject"]]["auto" if q["kind"] in ("single", "multiple") else "self"] += 1
    report = ["# Study 全科題庫核對報告", "", f"來源 commit：`{commit}`", "", "## 科目清冊", "",
              "| 科目 | 可練習 | 規則判分 | 提交後自評 |", "|---|---:|---:|---:|"]
    report += [f"| {s} | {v['ready']} | {v['auto']} | {v['self']} |" for s, v in counts.items()]
    report += ["", "## 判分原則", "", "原卷或逐題檔明列且能無歧義正規化的選擇題採規則判分；其餘題目不猜答案，提交後顯示原卷參考答案或詳解頁，由學生自評。圖表題同時附上原卷頁面。", "",
               "原始 PDF 與 Markdown 均未修改。原先兩題原卷疑義仍維持停用。", ""]
    (OUT / "ALL_SUBJECTS_REPORT.md").write_text("\n".join(report))
    print(json.dumps({"questions": len(catalog["questions"]), "subjects": counts}, ensure_ascii=False, indent=2))


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("--source", type=Path, default=Path("/home/ubuntu/study-source"))
    main(parser.parse_args().source)
