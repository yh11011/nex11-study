#!/usr/bin/env python3
"""Organize and structure questions into a clean relational database schema.

Separates each question into:
- 題目類型 (question_type)
- 題幹 (stem)
- 選項 A~E (option_a, option_b, option_c, option_d, option_e)
- 答案 (answer)
- 詳解 (explanation)
- 難度 (difficulty)
- 原本既有欄位 (id, source_id, subject, year, term, number, unit, concept, grading, status, images, source, version, etc.)

Stores results directly in SQLite database table `questions` and writes JSON export.
"""
from __future__ import annotations

import argparse
import hashlib
import json
import os
import re
import sqlite3
import sys
import time
from pathlib import Path
from typing import Any, Dict, List, Optional, Tuple

ROOT = Path(__file__).resolve().parents[1]
DEFAULT_DB = ROOT / "data" / "study.db"
DEFAULT_CATALOG = ROOT / "data" / "catalog.json"
DEFAULT_SOURCE = Path("/home/ubuntu/study-source")
if not DEFAULT_SOURCE.exists():
    alt_source = ROOT.parent / "study-source"
    if alt_source.exists():
        DEFAULT_SOURCE = alt_source

MD_SUBJECTS = {
    "國語文": "chinese",
    "英語文": "english",
    "地科": "earth-science",
    "歷史": "history",
    "公民": "civics",
    "化學": "chemistry",
    "物理": "physics",
    "數學": "math",
    "地理": "geography",
}


def clean_text(text: str) -> str:
    if not text:
        return ""
    text = text.replace("\r\n", "\n").replace("\r", "\n")
    text = text.replace("\u3000", " ")
    return text.strip()


def extract_difficulty_number(diff_str: str) -> str:
    """Extract difficulty rating as a pure number, eliminating star symbols."""
    if not diff_str:
        return ""
    m = re.search(r"([1-6])\s*/\s*6", diff_str) or re.search(r"([1-6])\s*級", diff_str)
    if m:
        return m.group(1)
    stars = diff_str.count("★")
    if stars > 0:
        return str(stars)
    m_digit = re.search(r"[1-6]", diff_str)
    if m_digit:
        return m_digit.group(0)
    cleaned = re.sub(r"[★☆]", "", diff_str).strip()
    return cleaned


PREFIX_DELIMITERS = set(" \t\n\r，。；！？：:）)、,.;!?）]")


def determine_question_type(kind: str, big_title: str = "", body: str = "", source_id: str = "") -> str:
    """Determine human-readable question type (題目類型)."""
    sid = (source_id or "").lower()
    if "非選" in sid or "手寫" in sid or "計算" in sid or "簡答" in sid:
        return "非選題"
    if kind == "written":
        if re.search(r"_{2,}|（\s*填空\s*）|□|[=＝]\s*_{2,}|為\s*_{2,}|為\s*□", body):
            return "選填題"
        return "非選題"

    title = (big_title or "").strip()
    if "多選" in title or "多重" in title:
        return "多選題"
    if "單選" in title or "單一" in title:
        return "單選題"
    if "選填" in title or "填充" in title or "填空" in title:
        return "選填題"
    if "混合" in title:
        return "混合題"
    if "非選" in title or "計算" in title or "申論" in title or "簡答" in title:
        return "非選題"

    # Fallback to kind
    if kind == "single":
        return "單選題"
    if kind == "multiple":
        return "多選題"
    return "選擇題" if kind in ("single", "multiple") else "非選題"


def extract_stem_and_options(
    body: str, raw_options: Optional[List[Any]] = None
) -> Tuple[str, Optional[str], Optional[str], Optional[str], Optional[str], Optional[str]]:
    """Separate stem and options (A, B, C, D, E) from body text without dropping choices.

    Returns: (stem, option_a, option_b, option_c, option_d, option_e)
    """
    body = clean_text(body)
    raw_opts = raw_options or []

    # Case 1: Pre-extracted options with full wording (e.g. APCS or pre-split)
    is_label_only = all(re.fullmatch(r"[A-E1-5]", str(o).strip(), re.I) for o in raw_opts) if raw_opts else True
    if raw_opts and not is_label_only:
        opts_str = [clean_text(str(o)) for o in raw_opts]
        return (
            body,
            opts_str[0] if len(opts_str) > 0 else None,
            opts_str[1] if len(opts_str) > 1 else None,
            opts_str[2] if len(opts_str) > 2 else None,
            opts_str[3] if len(opts_str) > 3 else None,
            opts_str[4] if len(opts_str) > 4 else None,
        )

    # Style 1: Letter paren: (A) / （A）
    m_a_paren = re.search(r"[（(]\s*A\s*[）)]\s*", body, re.I)
    # Style 2: Digit paren: (1) / （1）
    m_1_paren = re.search(r"[（(]\s*1\s*[）)]\s*", body)

    markers = []
    if m_a_paren:
        start_search = 0
        for lbl in ["A", "B", "C", "D", "E"]:
            pat = re.compile(rf"[（(]\s*{lbl}\s*[）)]\s*", re.I)
            m = pat.search(body, start_search)
            if m:
                markers.append({"label": lbl, "start": m.start(), "end": m.end()})
                start_search = m.end()
            else:
                break
    elif m_1_paren:
        start_search = 0
        for d in ["1", "2", "3", "4", "5"]:
            pat = re.compile(rf"[（(]\s*{d}\s*[）)]\s*")
            m = pat.search(body, start_search)
            if m:
                # Guard for 1 at index 0 being question number
                if d == "1" and m.start() == 0 and re.match(r"^\s*1[.．、]", body):
                    m_next = pat.search(body, m.end())
                    if m_next:
                        m = m_next
                    else:
                        break
                markers.append({"label": d, "start": m.start(), "end": m.end()})
                start_search = m.end()
            else:
                break
    else:
        # Style 3: Letter dot/comma: A. / A． / A、
        start_pos = 0
        dot_markers = []
        for lbl in ["A", "B", "C", "D", "E"]:
            pat = re.compile(rf"{lbl}[.．、]\s*", re.I)
            m = pat.search(body, start_pos)
            if m:
                idx = m.start()
                if idx == 0 or body[idx - 1] in PREFIX_DELIMITERS:
                    dot_markers.append({"label": lbl, "start": m.start(), "end": m.end()})
                    start_pos = m.end()
                else:
                    break
            else:
                break
        if len(dot_markers) >= 2:
            markers = dot_markers
        else:
            # Style 4: Digit dot/comma: 1. / 1． / 1、
            start_pos = 0
            d_markers = []
            for d in ["1", "2", "3", "4", "5"]:
                pat = re.compile(rf"{d}[.．、]\s*")
                m = pat.search(body, start_pos)
                if m:
                    idx = m.start()
                    if d == "1" and idx < 10 and re.match(r"^\s*1[.．、]", body):
                        m2 = pat.search(body, m.end())
                        if m2 and (m2.start() == 0 or body[m2.start() - 1] in PREFIX_DELIMITERS):
                            m = m2
                            idx = m.start()
                        else:
                            break
                    if idx == 0 or body[idx - 1] in PREFIX_DELIMITERS:
                        d_markers.append({"label": d, "start": m.start(), "end": m.end()})
                        start_pos = m.end()
                    else:
                        break
                else:
                    break
            if len(d_markers) >= 2:
                markers = d_markers

    if len(markers) >= 2:
        stem = body[:markers[0]["start"]].strip()
        opts = []
        for i in range(len(markers)):
            s = markers[i]["end"]
            e = markers[i + 1]["start"] if i + 1 < len(markers) else len(body)
            opt_text = body[s:e].strip()
            if i == len(markers) - 1:
                # Strip trailing leaked answer marker e.g. 。B or 。BC
                opt_text = re.sub(r"[。．]\s*[A-E]{1,5}\s*$", "", opt_text).strip()
            opts.append(opt_text if opt_text else None)

        return (
            stem,
            opts[0] if len(opts) > 0 else None,
            opts[1] if len(opts) > 1 else None,
            opts[2] if len(opts) > 2 else None,
            opts[3] if len(opts) > 3 else None,
            opts[4] if len(opts) > 4 else None,
        )

    return (body, None, None, None, None, None)


def audit_question_integrity(q: Dict[str, Any]) -> List[str]:
    """Strict structural verification for stem and options stability."""
    problems = []
    stem = clean_text(q.get("stem") or q.get("body") or "")
    q_type = q.get("question_type") or ("選擇題" if q.get("kind") in ("single", "multiple") else "非選題")
    is_choice = q.get("kind") in ("single", "multiple") or q_type in ("單選題", "多選題", "選擇題")

    if not stem:
        problems.append("題幹為空")
    elif len(stem) < 5 and not any(tag in stem for tag in ("如圖", "如右圖", "附圖")):
        problems.append("題幹過短（不足5字）")
    elif re.fullmatch(r"[\d０-９A-Ja-j.．、,，:：;；()（）\[\]\-–—/\s]+", stem):
        problems.append("題幹僅有題號或標點符號")

    # Generic prompts without images
    images = q.get("images") or []
    if isinstance(images, str):
        try:
            images = json.loads(images)
        except Exception:
            images = []
    if any(p in stem for p in ("請依原題作答", "請依下方原卷作答", "來源文字不完整")):
        if not images:
            problems.append("題幹為圖片提示文字但缺少對應圖片")

    # Answer snippets mistakenly imported as questions
    if re.search(r"^\s*(?:第\s*)?\d{1,3}\s*[.．、]\s*(?:答案\s*[:：]?\s*)?(?:[（(]?[A-E1-5][）)]?\s*)+[。．，,；;：:]", stem, re.I):
        problems.append("題幹混入答案／詳解標記，不是原始題目")

    # Choice questions: options must not be empty or missing
    if is_choice:
        opt_a = q.get("option_a")
        opt_b = q.get("option_b")
        opt_c = q.get("option_c")
        opt_d = q.get("option_d")
        opt_e = q.get("option_e")

        raw_opts = q.get("options") or []
        if not opt_a or not str(opt_a).strip() or not opt_b or not str(opt_b).strip():
            problems.append("選擇題缺少選項 A 或 B")
        elif len(raw_opts) >= 4 and (not opt_c or not str(opt_c).strip() or not opt_d or not str(opt_d).strip()):
            problems.append("選擇題缺少選項 C 或 D")
        elif len(raw_opts) == 5 and (not opt_e or not str(opt_e).strip()):
            problems.append("選擇題缺少選項 E")

        # Check for unextracted choices trapped in stem
        if (opt_a is None or opt_b is None) and re.search(r"[（(]\s*[A-D]\s*[）)]", stem):
            problems.append("選擇題題幹殘留未分離之選項標記")

    # Check for glued multiple questions in stem or option E
    if re.search(r"\n\s*(?:\([^\)]*\)\s*)?[2-9]\s*[.．、]\s*(?!\d)", stem):
        m = re.findall(r"(?:\n|\A)\s*(?:\([^\)]*\)\s*)?([1-9]\d?)\s*[.．、]\s*(?!\d)", stem)
        if len(m) > 1:
            problems.append("題幹黏結多道題目")

    opt_e = q.get("option_e")
    if opt_e and re.search(r"\n\s*(?:\([^\)]*\)\s*)?[2-9]\s*[.．、]\s*(?!\d)", str(opt_e)):
        problems.append("選項黏結多道題目")

    return problems


def build_source_records(source_root: Path) -> Dict[str, Dict[str, Any]]:
    """Index source markdown questions by source_id keys for complete metadata enrichment."""
    records: Dict[str, Dict[str, Any]] = {}
    base = source_root / "高二歷屆md版"
    if not base.exists():
        return records

    for sub_name, slug in MD_SUBJECTS.items():
        sub_dir = base / sub_name
        if not sub_dir.exists():
            continue
        for p in sub_dir.glob("*/*/*.md"):
            if p.name.startswith("_") or p.name in ("README.md", "SKILL.md"):
                continue
            try:
                txt = p.read_text(errors="replace")
            except Exception:
                continue

            meta = {}
            for line in txt.splitlines():
                m = re.match(r"^- \*\*([^\*]+)\*\*：(.*)$", line.strip())
                if m:
                    meta[m.group(1).strip()] = m.group(2).strip()

            # Question number
            m_num = re.search(r"第([^_]+?)題", p.stem)
            raw_num_field = meta.get("題號", m_num.group(1) if m_num else p.stem)
            num_clean = re.sub(r"\[([^\]]+)\]\(.*?\)", r"\1", raw_num_field).replace("`", "").strip().removeprefix("第").removesuffix("題")

            # Year
            try:
                year = int(p.parent.name[:3])
            except ValueError:
                m_yr = re.search(r"\d+", meta.get("年份", ""))
                year = int(m_yr.group(0)) if m_yr else 0

            prefix = p.stem.split("_第", 1)[0]

            # Extract answer
            raw_ans = meta.get("正確答案", "")
            clean_ans = re.sub(r"[`\'\"]", "", raw_ans).strip()
            if "未附" in clean_ans or "待確認" in clean_ans or "無簡答" in clean_ans:
                clean_ans = ""

            # Extract difficulty
            diff = extract_difficulty_number(meta.get("難易度", "").strip())

            # Extract explanation
            expl = ""
            expl_match = re.search(
                r"###\s*💡\s*(?:詳解[與與]解題思路|詳解|解析)\s*\n(.*?)(?=\n<details|\n---|\n## |\Z)",
                txt,
                re.S,
            )
            if expl_match:
                expl = expl_match.group(1).strip()
            else:
                expl_inline = re.search(r"(?:詳解|解析)[：:](.+)", txt)
                if expl_inline:
                    expl = expl_inline.group(1).strip()

            term = f"{meta.get('學期', '')} {meta.get('段考', '')}".strip()
            unit = re.sub(r"\[([^\]]+)\]\(.*?\)", r"\1", meta.get("核心單元", "")).strip()
            concept = re.sub(r"\[([^\]]+)\]\(.*?\)", r"\1", meta.get("知識點", "")).strip()
            big_title = meta.get("大題", "")

            body_match = re.search(r"## 題目內容\s*\n(.*?)(?=\n---|\n## |\Z)", txt, re.S)
            raw_body = body_match.group(1).strip() if body_match else ""

            entry = {
                "path": p,
                "raw_text": txt,
                "raw_body": raw_body,
                "subject": sub_name,
                "year": year,
                "term": term,
                "number": num_clean,
                "big_title": big_title,
                "unit": unit,
                "concept": concept,
                "answer": clean_ans,
                "difficulty": diff,
                "explanation": expl,
                "source_file": meta.get("來源檔案", p.name),
            }

            # Generate multiple keys so catalog questions can match reliably
            # Format 1: slug-year-prefix-number (used by extend_all_subjects)
            sid1 = f"{slug}-{year}-{prefix}-{num_clean}"
            # Format 2: slug-year-number (used by build_bank)
            sid2 = f"{slug}-{year}-{num_clean.lstrip('0')}"
            sid3 = f"{slug}-{year}-{num_clean}"
            # Format 4: slug-year-prefix-01 (zero padded)
            sid4 = f"{slug}-{year}-{prefix}-{num_clean.zfill(2)}"

            records[sid1] = entry
            records[sid2] = entry
            records[sid3] = entry
            records[sid4] = entry

    return records


def init_questions_table(conn: sqlite3.Connection) -> None:
    """Create the structured questions table and indexes if they do not exist."""
    conn.executescript(
        """
        CREATE TABLE IF NOT EXISTS questions (
            id TEXT PRIMARY KEY,
            source_id TEXT NOT NULL,
            question_type TEXT NOT NULL,
            stem TEXT NOT NULL,
            option_a TEXT,
            option_b TEXT,
            option_c TEXT,
            option_d TEXT,
            option_e TEXT,
            answer TEXT,
            explanation TEXT,
            difficulty TEXT,
            subject TEXT NOT NULL,
            year INTEGER,
            term TEXT,
            number TEXT,
            unit TEXT,
            concept TEXT,
            grading TEXT DEFAULT 'auto',
            status TEXT DEFAULT 'ready',
            images TEXT,
            source TEXT,
            version TEXT,
            active INTEGER NOT NULL DEFAULT 1,
            created_at REAL,
            updated_at REAL
        );
        CREATE INDEX IF NOT EXISTS idx_questions_source_id ON questions(source_id);
        CREATE INDEX IF NOT EXISTS idx_questions_subject ON questions(subject);
        CREATE INDEX IF NOT EXISTS idx_questions_year ON questions(year);
        CREATE INDEX IF NOT EXISTS idx_questions_type ON questions(question_type);
        """
    )


def organize_and_import(
    db_path: Path = DEFAULT_DB,
    catalog_path: Path = DEFAULT_CATALOG,
    source_root: Path = DEFAULT_SOURCE,
    output_json: Optional[Path] = None,
    include_all_source: bool = False,
) -> Dict[str, Any]:
    """Extract, organize, and store structured questions in SQLite."""
    print(f"Reading catalog from: {catalog_path}")
    catalog = json.loads(catalog_path.read_text(encoding="utf-8")) if catalog_path.exists() else {"questions": []}
    cat_questions = catalog.get("questions", [])

    print(f"Indexing source metadata from: {source_root}...")
    source_records = build_source_records(source_root)
    print(f"Indexed metadata keys: {len(source_records)}")

    now = time.time()
    organized_records = []
    seen_ids = set()

    for q in cat_questions:
        qid = q.get("source_id", "")
        # Find matching source record
        meta = source_records.get(qid)
        if not meta:
            # Try alternate key format only for standard choice questions
            parts = qid.split("-")
            if len(parts) >= 3 and not any(k in qid for k in ("非選", "手寫", "計算")):
                alt_key = f"{parts[0]}-{parts[1]}-{parts[-1].lstrip('0')}"
                meta = source_records.get(alt_key) or {}
            else:
                meta = {}

        body = q.get("body", "")
        raw_options = q.get("options", [])
        kind = q.get("kind", "written")
        big_title = meta.get("big_title", "")

        q_type = determine_question_type(kind, big_title, body, source_id=qid)
        stem, opt_a, opt_b, opt_c, opt_d, opt_e = extract_stem_and_options(body, raw_options)

        # Answer
        raw_ans = q.get("answer", "")
        correct_list = q.get("correct", [])
        ans_str = ""
        if correct_list:
            ans_str = "、".join(str(c) for c in correct_list)
        elif raw_ans and "原卷" not in raw_ans and "請依" not in raw_ans:
            ans_str = raw_ans.replace("正確選項：", "").strip()
        elif meta.get("answer"):
            ans_str = meta["answer"]

        explanation = meta.get("explanation", "")
        difficulty = extract_difficulty_number(meta.get("difficulty", "") or q.get("difficulty", ""))

        subject = q.get("subject", meta.get("subject", ""))
        year = int(q.get("year", meta.get("year", 0)))
        term = meta.get("term", "")
        unit = meta.get("unit", "")
        concept = q.get("concept", meta.get("concept", ""))
        source_name = q.get("source", meta.get("source_file", ""))
        version = q.get("version", hashlib.sha256(qid.encode()).hexdigest()[:16])
        status = q.get("status", "ready")
        grading = q.get("grading", "auto" if kind in ("single", "multiple") and ans_str else "self")
        images_json = json.dumps(q.get("images", []), ensure_ascii=False)

        # Clean prior structural audit issues to allow recovery
        prior_issue = str(q.get("issue", "")).strip()
        prior_parts = [p.strip() for p in prior_issue.split("；") if p.strip() and not p.startswith("試題結構檢查未通過") and not p.startswith("匯入檢查未通過")]
        base_status = "ready" if (not prior_parts and q.get("text_status") != "image_fallback") else q.get("status", "ready")

        # Structural integrity audit
        integrity_problems = audit_question_integrity({
            "stem": stem, "body": body, "question_type": q_type, "kind": kind,
            "option_a": opt_a, "option_b": opt_b, "option_c": opt_c, "option_d": opt_d, "option_e": opt_e,
            "options": raw_options, "images": q.get("images", [])
        })
        if integrity_problems:
            status = "disputed"
            guard = "試題結構檢查未通過：" + "；".join(integrity_problems)
            q["issue"] = ("；".join(prior_parts) + "；" + guard).strip("；") if prior_parts else guard
        else:
            status = base_status
            q["issue"] = "；".join(prior_parts)

        # Enrich catalog question in-place
        q["question_type"] = q_type
        q["stem"] = stem
        q["option_a"] = opt_a
        q["option_b"] = opt_b
        q["option_c"] = opt_c
        q["option_d"] = opt_d
        q["option_e"] = opt_e
        q["difficulty"] = difficulty
        q["explanation"] = explanation
        q["status"] = status

        record_id = f"{qid}-{version}" if "version" in q else qid
        record = {
            "id": record_id,
            "source_id": qid,
            "question_type": q_type,
            "stem": stem,
            "option_a": opt_a,
            "option_b": opt_b,
            "option_c": opt_c,
            "option_d": opt_d,
            "option_e": opt_e,
            "answer": ans_str,
            "explanation": explanation,
            "difficulty": difficulty,
            "subject": subject,
            "year": year,
            "term": term,
            "number": str(q.get("number", meta.get("number", ""))),
            "unit": unit,
            "concept": concept,
            "grading": grading,
            "status": status,
            "images": images_json,
            "source": source_name,
            "version": version,
            "active": 1,
            "created_at": now,
            "updated_at": now,
        }
        organized_records.append(record)
        seen_ids.add(qid)

    # Save updated catalog.json if it exists
    if catalog_path.exists():
        print(f"Updating catalog with structured fields: {catalog_path}...")
        catalog_path.write_text(json.dumps(catalog, ensure_ascii=False, indent=2), encoding="utf-8")

    # If include_all_source is requested, add remaining unique questions from markdown source
    if include_all_source:
        print("Including all additional questions from source repository...")
        unique_paths = {entry["path"]: entry for entry in source_records.values()}
        for p, meta in unique_paths.items():
            num = meta["number"]
            yr = meta["year"]
            slug = MD_SUBJECTS.get(meta["subject"], "other")
            prefix = p.stem.split("_第", 1)[0]
            sid = f"{slug}-{yr}-{prefix}-{num}"
            if sid in seen_ids or f"{slug}-{yr}-{num}" in seen_ids:
                continue

            raw_body = meta["raw_body"]
            q_type = determine_question_type("", meta.get("big_title", ""), raw_body, source_id=sid)
            stem, opt_a, opt_b, opt_c, opt_d, opt_e = extract_stem_and_options(raw_body)
            version = hashlib.sha256((sid + raw_body).encode()).hexdigest()[:16]

            src_status = "ready"
            problems = audit_question_integrity({
                "stem": stem, "body": raw_body, "question_type": q_type,
                "option_a": opt_a, "option_b": opt_b, "option_c": opt_c, "option_d": opt_d, "option_e": opt_e,
                "options": ["A", "B", "C", "D", "E"] if q_type in ("單選題", "多選題") else [],
                "images": []
            })
            if problems:
                src_status = "disputed"

            record = {
                "id": f"{sid}-{version}",
                "source_id": sid,
                "question_type": q_type,
                "stem": stem,
                "option_a": opt_a,
                "option_b": opt_b,
                "option_c": opt_c,
                "option_d": opt_d,
                "option_e": opt_e,
                "answer": meta.get("answer", ""),
                "explanation": meta.get("explanation", ""),
                "difficulty": extract_difficulty_number(meta.get("difficulty", "")),
                "subject": meta["subject"],
                "year": yr,
                "term": meta["term"],
                "number": num,
                "unit": meta["unit"],
                "concept": meta["concept"],
                "grading": "auto" if meta.get("answer") and q_type in ("單選題", "多選題") else "self",
                "status": src_status,
                "images": "[]",
                "source": meta["source_file"],
                "version": version,
                "active": 1,
                "created_at": now,
                "updated_at": now,
            }
            organized_records.append(record)
            seen_ids.add(sid)

    # Save to SQLite
    print(f"Writing {len(organized_records)} structured questions to SQLite: {db_path}...")
    db_path.parent.mkdir(parents=True, exist_ok=True)
    conn = sqlite3.connect(db_path)
    init_questions_table(conn)

    cursor = conn.cursor()
    cursor.execute("UPDATE questions SET active=0")

    insert_sql = """
        INSERT INTO questions (
            id, source_id, question_type, stem, option_a, option_b, option_c, option_d, option_e,
            answer, explanation, difficulty, subject, year, term, number, unit, concept,
            grading, status, images, source, version, active, created_at, updated_at
        ) VALUES (
            :id, :source_id, :question_type, :stem, :option_a, :option_b, :option_c, :option_d, :option_e,
            :answer, :explanation, :difficulty, :subject, :year, :term, :number, :unit, :concept,
            :grading, :status, :images, :source, :version, :active, :created_at, :updated_at
        ) ON CONFLICT(id) DO UPDATE SET
            question_type=excluded.question_type,
            stem=excluded.stem,
            option_a=excluded.option_a,
            option_b=excluded.option_b,
            option_c=excluded.option_c,
            option_d=excluded.option_d,
            option_e=excluded.option_e,
            answer=excluded.answer,
            explanation=excluded.explanation,
            difficulty=excluded.difficulty,
            subject=excluded.subject,
            year=excluded.year,
            term=excluded.term,
            number=excluded.number,
            unit=excluded.unit,
            concept=excluded.concept,
            grading=excluded.grading,
            status=excluded.status,
            images=excluded.images,
            source=excluded.source,
            version=excluded.version,
            active=1,
            updated_at=excluded.updated_at
    """
    cursor.executemany(insert_sql, organized_records)
    conn.commit()
    conn.close()

    # Write output JSON if requested
    if output_json:
        print(f"Writing structured JSON export to: {output_json}...")
        output_json.parent.mkdir(parents=True, exist_ok=True)
        output_json.write_text(
            json.dumps({"questions": organized_records}, ensure_ascii=False, indent=2),
            encoding="utf-8",
        )

    # Summary statistics
    stats = {
        "total_organized": len(organized_records),
        "with_option_a": sum(1 for r in organized_records if r["option_a"] is not None),
        "with_option_e": sum(1 for r in organized_records if r["option_e"] is not None),
        "with_difficulty": sum(1 for r in organized_records if bool(r["difficulty"])),
        "with_explanation": sum(1 for r in organized_records if bool(r["explanation"])),
        "with_answer": sum(1 for r in organized_records if bool(r["answer"])),
        "by_type": {},
    }
    for r in organized_records:
        t = r["question_type"]
        stats["by_type"][t] = stats["by_type"].get(t, 0) + 1

    return stats


def main() -> None:
    parser = argparse.ArgumentParser(description="Organize questions into structured database columns.")
    parser.add_argument("--db", type=Path, default=DEFAULT_DB, help="SQLite database path")
    parser.add_argument("--catalog", type=Path, default=DEFAULT_CATALOG, help="Catalog JSON path")
    parser.add_argument("--source", type=Path, default=DEFAULT_SOURCE, help="study-source path")
    parser.add_argument("--output-json", type=Path, default=ROOT / "data" / "questions_structured.json", help="Export path for JSON")
    parser.add_argument("--all-source", action="store_true", help="Include all questions from markdown source repository")
    args = parser.parse_args()

    stats = organize_and_import(
        db_path=args.db,
        catalog_path=args.catalog,
        source_root=args.source,
        output_json=args.output_json,
        include_all_source=args.all_source,
    )
    print("\nOrganization Complete:")
    print(json.dumps(stats, ensure_ascii=False, indent=2))


if __name__ == "__main__":
    main()
