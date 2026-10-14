#!/usr/bin/env python3
"""Extract all CEEC GSAT questions and answers since 108 Curriculum (111-115).

Requirements:
1. All GSAT subjects from 111 to 115: 國綜, 國寫, 英文, 數學A, 數學B, 社會, 自然.
2. Store in database without interfering with the currently running website (active = 0).
3. Question and answer stored separately (stem vs answer).
4. Reading passage and questions must NOT be separated; reading passage is merged into question stem.
"""
from __future__ import annotations

import hashlib
import json
import os
import re
import sqlite3
import time
from pathlib import Path
from typing import Any, Dict, List, Optional, Tuple

import fitz

ROOT = Path(__file__).resolve().parents[1]
CEEC_DIR = ROOT / "data" / "ceec_gsat"
DB_PATH = ROOT / "data" / "study.db"
JSON_OUT_PATH = ROOT / "data" / "gsat_108_questions.json"

SUBJECT_MAP = {
    "國綜": "國語文",
    "國寫": "國語文",
    "英文": "英語文",
    "數學A": "數學 A",
    "數學B": "數學 B",
    "社會": "社會",
    "自然": "自然",
}

SUBJECT_CODE = {
    "國綜": "chinese",
    "國寫": "chinese-writing",
    "英文": "english",
    "數學A": "math-a",
    "數學B": "math-b",
    "社會": "social",
    "自然": "natural",
}


def parse_choice_answers(exam_dir: Path) -> Dict[str, str]:
    ans_pdfs = list(exam_dir.glob("選擇*.pdf"))
    if not ans_pdfs:
        return {}
    doc = fitz.open(ans_pdfs[0])
    tbls = doc[0].find_tables().tables
    if not tbls:
        return {}

    extracted = {}
    subblanks = {}
    for t in tbls:
        table_rows = t.extract()
        if not table_rows:
            continue
        header = table_rows[0]
        q_cols = [i for i, h in enumerate(header) if str(h or "").strip() == "題號"]
        for r in table_rows[1:]:
            for qc in q_cols:
                q_val = str(r[qc] or "").strip().replace("\n", "")
                if not q_val:
                    continue
                ans_col = qc + 1
                while ans_col < len(r) and (str(header[ans_col] or "").strip() == "題號" or r[ans_col] is None):
                    if ans_col + 1 < len(r) and str(header[ans_col + 1] or "").strip() == "答案":
                        ans_col += 1
                        break
                    ans_col += 1
                if ans_col < len(r):
                    a_val = str(r[ans_col] or "").strip().replace("\n", "")
                    m_sub = re.match(r"^(\d+)-(\d+)$", q_val)
                    if m_sub:
                        subblanks.setdefault(m_sub.group(1), {})[int(m_sub.group(2))] = a_val
                    elif q_val.isdigit():
                        extracted[q_val] = a_val

    for main_q, subs in subblanks.items():
        extracted[main_q] = "".join(subs[k] for k in sorted(subs.keys()))
    return extracted


def parse_nonchoice(exam_dir: Path) -> Dict[str, Dict[str, str]]:
    nonchoice_pdfs = list(exam_dir.glob("非選擇*.pdf"))
    if not nonchoice_pdfs:
        return {}
    doc = fitz.open(nonchoice_pdfs[0])
    text = "\n".join(page.get_text() for page in doc)

    results = {}
    markers = list(re.finditer(r"(?:^|\n)\s*(第\s*\d+\s*題|第[一二]大?題)", text))
    for i, m in enumerate(markers):
        q_label = m.group(1).replace(" ", "")
        start_pos = m.start()
        end_pos = markers[i + 1].start() if i + 1 < len(markers) else len(text)
        block = text[start_pos:end_pos].strip()

        q_num_match = re.search(r"\d+", q_label)
        q_num = q_num_match.group(0) if q_num_match else ("1" if "一" in q_label else "2")

        ans_match = re.search(
            r"(?:滿分參考答案|參考答案)[：:\s]*\n?([\s\S]*?)(?=(?:二、|\n)?(?:評分原則|評分標準)|\Z)",
            block,
        )
        rubric_match = re.search(r"(?:評分原則|評分標準)[：:\s]*\n?([\s\S]*)", block)

        ref_ans = ans_match.group(1).strip() if ans_match else block
        rubric = rubric_match.group(1).strip() if rubric_match else ""
        results[q_num] = {
            "answer": ref_ans,
            "explanation": rubric or block,
        }
    return results


def clean_pdf_pages(pdf_path: Path) -> List[str]:
    doc = fitz.open(pdf_path)
    clean_pages = []
    for p_idx, page in enumerate(doc):
        txt = page.get_text()
        if p_idx == 0 and ("－作答注意事項－" in txt or "請於考試開始鈴響起" in txt):
            continue
        lines = txt.split("\n")
        page_lines = []
        for l in lines:
            ls = l.strip()
            if not ls:
                continue
            if re.match(r"^(?:第\s*\d+\s*頁|共\s*\d+\s*頁|\d{3}年學測|.*考科|請記得在答題卷.*|-\s*\d+\s*-)\b", ls):
                continue
            page_lines.append(ls)
        clean_pages.append("\n".join(page_lines))
    return clean_pages


def extract_options(text: str) -> Tuple[str, Optional[str], Optional[str], Optional[str], Optional[str], Optional[str]]:
    r"""Extract options (A)-(E) or (1)-(5) from question text and return clean stem."""
    # Pattern 1: (A), (B), (C), (D), (E)
    opt_pat = re.compile(r"([（(][A-E1-5][）)]|[A-E1-5][.．、])\s*")
    matches = list(opt_pat.finditer(text))
    if len(matches) >= 2:
        # Check ascending order of labels
        labels = [re.sub(r"[（().．、\s)]", "", m.group(1)).upper() for m in matches]
        # Check if consecutive e.g. A, B, C, D or 1, 2, 3, 4
        is_alpha = all(l in "ABCDE" for l in labels)
        is_num = all(l in "12345" for l in labels)
        if (is_alpha or is_num) and len(labels) == len(set(labels)):
            clean_stem = text[: matches[0].start()].strip()
            opts: Dict[str, str] = {}
            for i in range(len(matches)):
                cur_m = matches[i]
                next_start = matches[i + 1].start() if i + 1 < len(matches) else len(text)
                opt_content = text[cur_m.end() : next_start].strip()
                lbl = labels[i]
                norm_lbl = chr(65 + int(lbl) - 1) if lbl.isdigit() else lbl
                opts[norm_lbl] = opt_content
            return (
                clean_stem,
                opts.get("A"),
                opts.get("B"),
                opts.get("C"),
                opts.get("D"),
                opts.get("E"),
            )
    return text.strip(), None, None, None, None, None


def parse_chinese_writing(year: int, exam_dir: Path) -> List[Dict[str, Any]]:
    docx_files = list(exam_dir.glob("*.docx"))
    pdf_files = list(exam_dir.glob("試題*.pdf"))
    nonchoice = parse_nonchoice(exam_dir)
    full_text = ""
    if pdf_files:
        clean_pages = clean_pdf_pages(pdf_files[0])
        full_text = "\n".join(clean_pages)

    questions = []
    # Split into 第一大題 and 第二大題
    parts = re.split(r"(?:^|\n)\s*(第一大題|第二大題|第一題|第二題)", full_text)
    part_dict = {}
    current_key = None
    for item in parts:
        item = item.strip()
        if item in ("第一大題", "第一題"):
            current_key = "1"
        elif item in ("第二大題", "第二題"):
            current_key = "2"
        elif current_key and item:
            part_dict[current_key] = item

    for q_num, title, default_prompt in [
        ("1", "第一題（知性統整判斷）", "請依文章內容回答問題。"),
        ("2", "第二題（情意感受抒發）", "請閱讀以下引導文字並撰寫作文。"),
    ]:
        body = part_dict.get(q_num, default_prompt)
        ans_info = nonchoice.get(q_num, {})
        q_id = f"gsat-{year}-chinese-writing-{q_num}"
        payload = {
            "id": q_id,
            "source_id": q_id,
            "question_type": "非選題",
            "stem": f"【國寫 {title}】\n{body}",
            "option_a": None,
            "option_b": None,
            "option_c": None,
            "option_d": None,
            "option_e": None,
            "answer": ans_info.get("answer", "請見評分原則與滿分指引"),
            "explanation": ans_info.get("explanation", ""),
            "difficulty": "3",
            "subject": "國語文",
            "year": year,
            "term": "學科能力測驗",
            "number": q_num,
            "unit": "國語文寫作能力測驗",
            "concept": "知性統整判斷" if q_num == "1" else "情意感受抒發",
            "grading": "manual",
            "status": "ready",
            "images": "[]",
            "source": f"{year}學測國寫試卷.pdf",
            "active": 0,
        }
        questions.append(payload)
    return questions


def parse_standard_exam(year: int, subject_raw: str, exam_dir: Path) -> List[Dict[str, Any]]:
    subject_norm = SUBJECT_MAP[subject_raw]
    sub_code = SUBJECT_CODE[subject_raw]
    pdf_files = list(exam_dir.glob("試題*.pdf"))
    if not pdf_files:
        return []

    choice_answers = parse_choice_answers(exam_dir)
    nonchoice_data = parse_nonchoice(exam_dir)
    clean_pages = clean_pdf_pages(pdf_files[0])
    full_text = "\n".join(clean_pages)

    # 1. Identify reading groups: (start_q, end_q, passage_text)
    # Match patterns like:
    # 6-8為題組。閱讀下文，回答6-8題。
    # 第11至15題為題組
    # 44-46題為題組
    group_pat = re.compile(
        r"(?:^|\n)\s*((?:第\s*)?(\d{1,2})\s*[-－~～到至]\s*(\d{1,2})\s*(?:題)?\s*(?:為題組|閱讀下文[^\n]*))",
        re.M,
    )
    groups = []
    for m in group_pat.finditer(full_text):
        g_start = int(m.group(2))
        g_end = int(m.group(3))
        if 1 <= g_start < g_end <= 80 and (g_end - g_start) <= 20:
            groups.append({
                "header": m.group(1),
                "start_idx": m.start(),
                "start_q": g_start,
                "end_q": g_end,
                "passage": "",
            })

    # For each group, extract passage up to where the first question starts
    for g in groups:
        first_q = g["start_q"]
        q_pat = re.compile(rf"(?:^|\n)\s*{first_q}[\.．]\s*", re.M)
        m_q = q_pat.search(full_text, g["start_idx"])
        if m_q:
            g["passage"] = full_text[g["start_idx"] : m_q.start()].strip()
        else:
            # Special handling for English cloze/discourse (e.g. 21-30, 31-34)
            if subject_raw == "英文" and g["start_q"] == 21:
                m_opt = re.search(r"\(A\)\s+[a-z]+", full_text[g["start_idx"]:], re.I)
                if m_opt:
                    g["passage"] = full_text[g["start_idx"] : g["start_idx"] + m_opt.start()].strip()
            elif subject_raw == "英文" and g["start_q"] == 31:
                m_opt = re.search(r"\(A\)\s+[A-Z]", full_text[g["start_idx"]:])
                if m_opt:
                    g["passage"] = full_text[g["start_idx"] : g["start_idx"] + m_opt.start()].strip()
            elif subject_raw == "英文" and g["start_q"] == 47:
                m_opt = re.search(r"\n47[-－\.]|\n47\s+", full_text[g["start_idx"]:])
                if m_opt:
                    g["passage"] = full_text[g["start_idx"] : g["start_idx"] + m_opt.start()].strip()

    # 2. Identify questions by number: (q_num, raw_text)
    # Questions start with e.g. "1. ", "2. ", up to max questions in choice_answers or text
    max_q = max([int(k) for k in choice_answers.keys()] or [50])
    q_spans = []
    for q_i in range(1, max_q + 1):
        # Look for question start marker
        pat = re.compile(rf"(?:^|\n)\s*{q_i}[\.．]\s*", re.M)
        m = pat.search(full_text)
        if m:
            q_spans.append((q_i, m.start(), m.end()))
        elif subject_raw == "英文" and 21 <= q_i <= 30:
            # English cloze blank: synthesized question marker
            q_spans.append((q_i, -1, -1))
        elif subject_raw == "英文" and 31 <= q_i <= 34:
            # English discourse blank: synthesized question marker
            q_spans.append((q_i, -1, -1))

    # Sort spans by position (with synthesized blanks placed by question index)
    q_spans.sort(key=lambda s: s[0])

    questions = []
    # Build each question
    for idx, (q_num, start_pos, text_start) in enumerate(q_spans):
        # Find which reading group this question belongs to
        matching_group = next(
            (g for g in groups if g["start_q"] <= q_num <= g["end_q"]), None
        )
        passage_text = matching_group["passage"] if matching_group else ""

        # Extract question raw text
        if start_pos != -1:
            # Normal question with explicit number
            # End is the start of the next question or next section
            next_start = len(full_text)
            for later_idx in range(idx + 1, len(q_spans)):
                if q_spans[later_idx][1] != -1:
                    next_start = q_spans[later_idx][1]
                    break
            raw_q_text = full_text[text_start:next_start].strip()
        else:
            # Synthesized English blank (21-30 or 31-34)
            if 21 <= q_num <= 30:
                raw_q_text = f"請依文意選填出最適合填入空格 ({q_num}) 的詞彙選項。"
            else:
                raw_q_text = f"請依篇章結構選出最適合填入空格 ({q_num}) 的句子選項。"

        # Extract options
        stem, opt_a, opt_b, opt_c, opt_d, opt_e = extract_options(raw_q_text)

        # Merge reading passage if part of a group
        if passage_text:
            stem = f"【閱讀素材／題組文章】\n{passage_text}\n\n{q_num}. {stem}"
        else:
            stem = f"{q_num}. {stem}"

        # Resolve answer and type
        ans_raw = choice_answers.get(str(q_num), "")
        nc_info = nonchoice_data.get(str(q_num), {})

        if ans_raw == "／" or (not ans_raw and nc_info):
            q_type = "非選題"
            final_ans = nc_info.get("answer", "請見非選擇題評分原則")
            final_exp = nc_info.get("explanation", "")
            grading = "manual"
        elif "數學" in subject_raw and 13 <= q_num <= 17:
            q_type = "選填題"
            final_ans = ans_raw
            final_exp = ""
            grading = "auto"
        elif len(ans_raw) > 1 and re.match(r"^[A-E1-5,]+$", ans_raw):
            q_type = "多選題"
            final_ans = ans_raw
            final_exp = ""
            grading = "auto"
        else:
            q_type = "單選題"
            final_ans = ans_raw
            final_exp = ""
            grading = "auto"

        # Ensure answer is separate from stem/options
        q_id = f"gsat-{year}-{sub_code}-{q_num}"
        record = {
            "id": q_id,
            "source_id": q_id,
            "question_type": q_type,
            "stem": stem,
            "option_a": opt_a,
            "option_b": opt_b,
            "option_c": opt_c,
            "option_d": opt_d,
            "option_e": opt_e,
            "answer": final_ans,
            "explanation": final_exp,
            "difficulty": "3",
            "subject": subject_norm,
            "year": year,
            "term": "學科能力測驗",
            "number": str(q_num),
            "unit": f"{year}學年度學科能力測驗",
            "concept": f"{subject_norm}歷屆試題",
            "grading": grading,
            "status": "ready",
            "images": "[]",
            "source": pdf_files[0].name,
            "active": 0,
        }
        questions.append(record)

    # In English, also append translation (中譯英) and composition (英文作文)
    if subject_raw == "英文":
        # Check nonchoice for translation & essay
        eng_nc_pdfs = list(exam_dir.glob("非選擇*.pdf"))
        trans_ans_1 = "請參考官方評分原則與標準譯句"
        trans_ans_2 = "請參考官方評分原則與標準譯句"
        essay_prompt = "請依引導主題撰寫英文作文。"
        if eng_nc_pdfs:
            nc_text = "\n".join(p.get_text() for p in fitz.open(eng_nc_pdfs[0]))
            m_tr1 = re.search(r"第一[句句][「\"]([^」\"]+)[」\"]", nc_text)
            m_tr2 = re.search(r"第二[句句][「\"]([^」\"]+)[」\"]", nc_text)
            if m_tr1 and m_tr2:
                q_id_tr1 = f"gsat-{year}-{sub_code}-translation-1"
                questions.append({
                    "id": q_id_tr1,
                    "source_id": q_id_tr1,
                    "question_type": "非選題",
                    "stem": f"【中譯英 第 1 題】\n請將下列中文句子翻譯成正確、通順的英文：\n「{m_tr1.group(1)}」",
                    "option_a": None,
                    "option_b": None,
                    "option_c": None,
                    "option_d": None,
                    "option_e": None,
                    "answer": "請見評分原則之參考譯法",
                    "explanation": nc_text[:1000],
                    "difficulty": "3",
                    "subject": subject_norm,
                    "year": year,
                    "term": "學科能力測驗",
                    "number": "非選-1",
                    "unit": "中譯英",
                    "concept": "中譯英",
                    "grading": "manual",
                    "status": "ready",
                    "images": "[]",
                    "source": pdf_files[0].name,
                    "active": 0,
                })
                q_id_tr2 = f"gsat-{year}-{sub_code}-translation-2"
                questions.append({
                    "id": q_id_tr2,
                    "source_id": q_id_tr2,
                    "question_type": "非選題",
                    "stem": f"【中譯英 第 2 題】\n請將下列中文句子翻譯成正確、通順的英文：\n「{m_tr2.group(1)}」",
                    "option_a": None,
                    "option_b": None,
                    "option_c": None,
                    "option_d": None,
                    "option_e": None,
                    "answer": "請見評分原則之參考譯法",
                    "explanation": nc_text[:1000],
                    "difficulty": "3",
                    "subject": subject_norm,
                    "year": year,
                    "term": "學科能力測驗",
                    "number": "非選-2",
                    "unit": "中譯英",
                    "concept": "中譯英",
                    "grading": "manual",
                    "status": "ready",
                    "images": "[]",
                    "source": pdf_files[0].name,
                    "active": 0,
                })
        # Add Essay prompt
        q_id_essay = f"gsat-{year}-{sub_code}-essay"
        questions.append({
            "id": q_id_essay,
            "source_id": q_id_essay,
            "question_type": "非選題",
            "stem": f"【英文作文】\n請依試卷指示與引導主題撰寫一篇英文作文（文長至少120個單詞）。",
            "option_a": None,
            "option_b": None,
            "option_c": None,
            "option_d": None,
            "option_e": None,
            "answer": "依內容、組織、文法句構、字彙拼字五等第評分",
            "explanation": "請參考英文作文評分指標",
            "difficulty": "4",
            "subject": subject_norm,
            "year": year,
            "term": "學科能力測驗",
            "number": "作文",
            "unit": "英文寫作",
            "concept": "英文作文",
            "grading": "manual",
            "status": "ready",
            "images": "[]",
            "source": pdf_files[0].name,
            "active": 0,
        })

    return questions


def main():
    print("Beginning GSAT (108 Curriculum, 111-115) extraction...")
    all_questions = []

    for year in range(111, 116):
        print(f"\n--- Processing Year {year} ---")
        for subj in ["國寫", "國綜", "英文", "數學A", "數學B", "社會", "自然"]:
            exam_dir = CEEC_DIR / f"{year}_{subj}"
            if not exam_dir.exists():
                print(f"Skipping {year}_{subj} (not found)")
                continue

            if subj == "國寫":
                qs = parse_chinese_writing(year, exam_dir)
            else:
                qs = parse_standard_exam(year, subj, exam_dir)

            print(f"  {year} {subj}: extracted {len(qs)} questions")
            all_questions.extend(qs)

    print(f"\nTotal questions collected across all subjects (111-115): {len(all_questions)}")

    # Save to JSON export
    JSON_OUT_PATH.write_text(
        json.dumps({"questions": all_questions}, ensure_ascii=False, indent=2),
        encoding="utf-8",
    )
    print(f"Saved JSON catalog to: {JSON_OUT_PATH}")

    # Store in SQLite database (BOTH in questions table and dedicated gsat_questions table)
    # CRITICAL: active = 0 to prevent ANY interference with the running website!
    print(f"Storing into SQLite database: {DB_PATH} (active = 0)...")
    conn = sqlite3.connect(DB_PATH)
    cur = conn.cursor()

    # Create gsat_questions table if not exists
    cur.execute("""
        CREATE TABLE IF NOT EXISTS gsat_questions (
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
            active INTEGER NOT NULL DEFAULT 0,
            created_at REAL,
            updated_at REAL
        )
    """)
    cur.execute("CREATE INDEX IF NOT EXISTS idx_gsat_subject ON gsat_questions(subject)")
    cur.execute("CREATE INDEX IF NOT EXISTS idx_gsat_year ON gsat_questions(year)")

    now = time.time()
    inserted_gsat = 0
    inserted_questions = 0

    for q in all_questions:
        payload_str = json.dumps(q, ensure_ascii=False, sort_keys=True)
        version = hashlib.sha256(payload_str.encode("utf-8")).hexdigest()[:16]

        # 1. Insert into gsat_questions
        cur.execute("""
            INSERT OR REPLACE INTO gsat_questions (
                id, source_id, question_type, stem, option_a, option_b, option_c, option_d, option_e,
                answer, explanation, difficulty, subject, year, term, number, unit, concept,
                grading, status, images, source, version, active, created_at, updated_at
            ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, 0, ?, ?)
        """, (
            q["id"], q["source_id"], q["question_type"], q["stem"],
            q["option_a"], q["option_b"], q["option_c"], q["option_d"], q["option_e"],
            q["answer"], q["explanation"], q["difficulty"], q["subject"], q["year"], q["term"],
            q["number"], q["unit"], q["concept"], q["grading"], q["status"],
            q["images"], q["source"], version, now, now
        ))
        inserted_gsat += 1

        # 2. Insert into main questions table with active = 0 (so it doesn't affect active questions)
        cur.execute("""
            INSERT INTO questions (
                id, source_id, question_type, stem, option_a, option_b, option_c, option_d, option_e,
                answer, explanation, difficulty, subject, year, term, number, unit, concept,
                grading, status, images, source, version, active, created_at, updated_at
            ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, 0, ?, ?)
            ON CONFLICT(id) DO UPDATE SET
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
                active=0,
                updated_at=excluded.updated_at
        """, (
            q["id"], q["source_id"], q["question_type"], q["stem"],
            q["option_a"], q["option_b"], q["option_c"], q["option_d"], q["option_e"],
            q["answer"], q["explanation"], q["difficulty"], q["subject"], q["year"], q["term"],
            q["number"], q["unit"], q["concept"], q["grading"], q["status"],
            q["images"], q["source"], version, now, now
        ))
        inserted_questions += 1

    conn.commit()
    conn.close()

    print(f"Successfully inserted {inserted_gsat} records into gsat_questions table.")
    print(f"Successfully synced {inserted_questions} records into questions table with active = 0.")


if __name__ == "__main__":
    main()
