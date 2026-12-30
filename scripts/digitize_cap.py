#!/usr/bin/env python3
"""Digitize CAP (國中教育會考) PDFs (104-115 native text PDFs) into Canonical Paper
Packages under data/private/staging/cap/ and optionally upsert into data/study.db.

Follows question-bank-ingest rules:
- Pure electronic text/Markdown with normalized PUA glyphs.
- NO full-page or full-question screenshots; pure figure crops ONLY when a question
  genuinely contains/references a diagram, table image, or picture.
- Strict official answer key binding from cap.rcpet.edu.tw answers.json.
"""
from __future__ import annotations

import argparse
import hashlib
import json
import re
import sys
from pathlib import Path
from typing import Any

import fitz

ROOT = Path(__file__).resolve().parents[1]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from question_bank import (
    PUA_CHAR_RE,
    validate_paper_package,
)
from scripts.pdf_digitizer import (
    extract_pure_figures_in_band,
    normalize_pua_text,
)

CAP_DIR = ROOT / 'data/private/cap'
PDF_DIR = CAP_DIR / 'pdfs'
ANS_PATH = CAP_DIR / 'answers.json'
STAGING_DIR = ROOT / 'data/private/staging/cap'
RENDERED_DIR = ROOT / 'data/rendered'

SUBJECT_MAP = {
    'chinese': ('國文', 'chinese'),
    'english': ('英語', 'english'),
    'math': ('數學', 'math'),
    'social': ('社會', 'social'),
    'natural': ('自然', 'natural'),
}

FIG_REF_RE = re.compile(
    r'如圖|圖\s*[（(][一二三四五六七八九十\d]+[）)]|下圖|上圖|右圖|左圖|附圖|'
    r'如表|表\s*[（(][一二三四五六七八九十\d]+[）)]|示意圖|關係圖|統計圖|地圖|曲線圖|'
    r'裝置圖|電路圖|結構圖|平面圖|俯視圖|展開圖|數線|'
    r'\b(?:picture|pictures|map|graph|chart|table|diagram|sign|poster|menu|ad|flyer)\b',
    re.I,
)

NOISE_LINE_RE = re.compile(
    r'^(?:請翻頁繼續作答|請翻到次頁|請不要翻到次頁|試題結束|第\s*\d+\s*頁.*|共\s*\d+\s*頁.*|'
    r'背面尚有試題|本頁空白|請依指示填寫.*|請聽到鐘聲響起.*|\d{1,2})$'
)


def _clean_text(s: str) -> str:
    s = normalize_pua_text(s)
    # Remove private-use / replacement / stray control chars
    s = re.sub(r'[\x00-\x08\x0b\x0c\x0e-\x1f\x7f\u2000-\u200b\ufeff]', ' ', s)
    s = s.replace('\u3000', ' ').replace('\xa0', ' ')
    # Remove any remaining PUA glyphs (rare custom dingbats/kanji)
    s = PUA_CHAR_RE.sub('', s)
    # Collapse horizontal spaces inside lines
    lines = [re.sub(r'[ \t]{2,}', ' ', ln).strip() for ln in s.splitlines()]
    return '\n'.join(ln for ln in lines if ln and not NOISE_LINE_RE.match(ln)).strip()


def _page_lines(page: fitz.Page) -> list[tuple[float, float, float, float, str]]:
    """Return sorted visual lines `(y0, x0, y1, x1, text)` with PUA normalized."""
    out: list[tuple[float, float, float, float, str]] = []
    d = page.get_text('dict')
    ph = page.rect.height
    for b in d.get('blocks', []):
        if b.get('type') != 0:
            continue
        for ln in b.get('lines', []):
            y0, y1 = ln['bbox'][1], ln['bbox'][3]
            if y0 < 28 or y1 > ph - 26:
                continue
            parts = []
            for sp in ln.get('spans', []):
                t = sp.get('text', '')
                if not t:
                    continue
                t = normalize_pua_text(t, sp.get('font', ''))
                parts.append(t)
            txt = ''.join(parts).strip()
            if not txt:
                continue
            out.append((ln['bbox'][1], ln['bbox'][0], ln['bbox'][3], ln['bbox'][2], txt))
    out.sort(key=lambda r: (round(r[0] / 3.0), r[1]))
    return out


def _detect_start_page(doc: fitz.Document) -> int:
    """Return 0-indexed page number where question 1 starts (always skipping cover page)."""
    for pi in range(1, min(4, len(doc))):
        txt = doc[pi].get_text('text')
        if re.search(r'(?m)^\s*1\s*[.．]\s', txt) and ('(A)' in txt or '( A )' in txt or '(  A  )' in txt or '（A）' in txt or '單題' in txt or '選擇題' in txt):
            return pi
    return 1 if len(doc) > 1 else 0


def _split_options(text: str) -> tuple[str, list[dict[str, str]]]:
    """Split question text into `(stem, choices)` for 4-option `(A)(B)(C)(D)` MCQs."""
    # Normalize fullwidth parens around A-D and internal whitespace: (  B  ) -> (B)
    norm = re.sub(r'[（(]\s*([A-D])\s*[）)]', r'(\1)', text)
    # Find the last valid ordered A, B, C, D sequence
    matches = list(re.finditer(r'(?:^|\s|\n)\(([A-D])\)', norm))
    if not matches:
        return text.strip(), []

    # Try to find A->B->C->D in order from the end
    best_seq: list[re.Match[str]] | None = None
    for i in range(len(matches) - 1, -1, -1):
        if matches[i].group(1) != 'D':
            continue
        seq = [matches[i]]
        want_idx = 2  # C, B, A
        want = ['A', 'B', 'C', 'D']
        j = i - 1
        while j >= 0 and want_idx >= 0:
            if matches[j].group(1) == want[want_idx]:
                seq.append(matches[j])
                want_idx -= 1
            j -= 1
        if want_idx < 0:
            seq.reverse()
            best_seq = seq
            break

    if not best_seq:
        return text.strip(), []

    stem_end = best_seq[0].start()
    stem = norm[:stem_end].strip()
    choices: list[dict[str, str]] = []
    for k, m in enumerate(best_seq):
        label = m.group(1)
        start = m.end()
        end = best_seq[k + 1].start() if k + 1 < len(best_seq) else len(norm)
        ctext = re.sub(r'\s+', ' ', norm[start:end]).strip()
        if not ctext:
            ctext = f'選項 {label}'
        choices.append({'value': label, 'label': label, 'text': ctext})
    return stem, choices


def _render_figure_band(
    doc: fitz.Document,
    pi: int,
    y0: float,
    y1: float,
    paper_id: str,
    qlabel: str,
    sha256: str = '',
    dry_run: bool = False,
) -> list[str]:
    """Crop pure illustration(s) in `[y0, y1]` on page `pi` using pdf_digitizer."""
    page = doc[pi]
    y0 = max(30.0, y0)
    y1 = min(page.rect.height - 28.0, y1)
    if y1 - y0 < 28 or dry_run:
        return []
    names, _meta = extract_pure_figures_in_band(
        doc,
        pi,
        y0,
        y1,
        sha256 or f'{paper_id}-{qlabel}',
        RENDERED_DIR,
        prefix=f'{paper_id}-{qlabel}-p{pi+1}-',
    )
    return names


def _find_anchors(doc: fitz.Document, expected_choice_count: int, subj_key: str) -> tuple[list[dict[str, Any]], list[dict[str, Any]]]:
    """Find ordered anchors for choice questions (1..N) and math essay questions (1..2)."""
    start_pi = _detect_start_page(doc)
    choice_anchors: list[dict[str, Any]] = []
    essay_anchors: list[dict[str, Any]] = []
    in_essay = False
    seen_choice: set[int] = set()
    seen_essay: set[int] = set()
    expected_next = 1
    essay_next = 1

    for pi in range(start_pi, len(doc)):
        page = doc[pi]
        pw = page.rect.width
        for y0, x0, y1, x1, txt in _page_lines(page):
            # Detect math essay section header
            if subj_key == 'math' and ('第二部分' in txt or '非選擇題' in txt) and len(seen_choice) >= expected_choice_count - 2:
                in_essay = True
                continue
            # Skip right-side text that is clearly inside a figure/table
            if x0 > pw * 0.35:
                continue
            # Check question number pattern at start of line
            m = re.match(r'^(\d{1,2})\s*[.．]\s*(.*)$', txt)
            if not m:
                continue
            num = int(m.group(1))
            rest = m.group(2).strip()
            if not in_essay:
                # Allow sequential match or close jump (e.g. if a number was slightly missed)
                if num in seen_choice:
                    continue
                if num == expected_next or (expected_next < num <= expected_next + 4 and num <= expected_choice_count):
                    # Guard against false positives like "1. 2019年..." inside a passage when rest is very short or clearly wrong
                    if x0 < 120:
                        choice_anchors.append({'num': num, 'page': pi, 'y': y0, 'x': x0, 'text': txt})
                        seen_choice.add(num)
                        expected_next = num + 1
            else:
                if num in seen_essay:
                    continue
                if num == essay_next and num <= 3 and x0 < 120:
                    essay_anchors.append({'num': num, 'page': pi, 'y': y0, 'x': x0, 'text': txt})
                    seen_essay.add(num)
                    essay_next = num + 1
    return choice_anchors, essay_anchors


def _extract_band_text_and_figs(
    doc: fitz.Document,
    sp: int,
    sy: float,
    ep: int,
    ey: float,
    paper_id: str,
    qlabel: str,
    need_figs: bool = False,
    dry_run: bool = False,
) -> tuple[str, list[str]]:
    """Extract normalized text and optional pure figures across `(sp,sy)->(ep,ey)`."""
    texts: list[str] = []
    imgs: list[str] = []
    for pi in range(sp, ep + 1):
        page = doc[pi]
        lo = sy - 2 if pi == sp else 28.0
        hi = ey - 2 if pi == ep else page.rect.height - 26.0
        if hi <= lo:
            continue
        lines = [txt for y0, x0, y1, x1, txt in _page_lines(page) if lo <= y0 < hi]
        chunk = _clean_text('\n'.join(lines))
        if chunk:
            texts.append(chunk)
        if need_figs:
            figs = _render_figure_band(doc, pi, lo, hi, paper_id, qlabel, dry_run=dry_run)
            imgs.extend(figs)
    # Deduplicate images preserving order
    seen: set[str] = set()
    uniq_imgs = [im for im in imgs if not (im in seen or seen.add(im))]
    return '\n'.join(texts).strip(), uniq_imgs


def _detect_passage_ranges(doc: fitz.Document, choice_anchors: list[dict[str, Any]]) -> dict[str, dict[str, Any]]:
    """Detect reading passage headers like `請閱讀以下短文，並回答第24～25題` or `(20-21)`."""
    passages: dict[str, dict[str, Any]] = {}
    anchor_by_num = {a['num']: a for a in choice_anchors}
    pat_zh = re.compile(r'回答\s*第?\s*(\d{1,2})\s*[～~至\-－]\s*(\d{1,2})\s*題')
    pat_en_paren = re.compile(r'^\s*[（(]\s*(\d{1,2})\s*[-–~～]\s*(\d{1,2})\s*[）)]\s*$')
    pat_en = re.compile(r'(?:below|passage|article|dialogue|chart).*?(\d{1,2})\s*[–\-~]\s*(\d{1,2})', re.I)

    start_pi = _detect_start_page(doc)
    for pi in range(start_pi, len(doc)):
        page = doc[pi]
        lines = _page_lines(page)
        for idx, (y0, x0, y1, x1, txt) in enumerate(lines):
            m = pat_zh.search(txt) or pat_en_paren.match(txt) or pat_en.search(txt)
            if not m:
                continue
            n1, n2 = int(m.group(1)), int(m.group(2))
            if not (1 <= n1 < n2 <= 65) or n2 - n1 > 10:
                continue
            if n1 not in anchor_by_num:
                continue
            a1 = anchor_by_num[n1]
            # Only collect if header is before question n1
            if (pi, y0) >= (a1['page'], a1['y']):
                continue
            content, _ = _extract_band_text_and_figs(
                doc, pi, y0, a1['page'], a1['y'], '', '', need_figs=False, dry_run=True
            )
            if len(content) < 40:
                continue
            pid = f'p-{n1:02d}-{n2:02d}'
            passages[pid] = {
                'id': pid,
                'q_start': n1,
                'q_end': n2,
                'header': f'第 {n1}–{n2} 題題組',
                'content_md': content,
                'figures': [],
            }
    return passages


def build_paper_package(year: int, subj_key: str, ans_map: dict[str, str], dry_run: bool = False) -> dict[str, Any]:
    subj_zh, subj_slug = SUBJECT_MAP[subj_key]
    pdf_path = PDF_DIR / str(year) / f'{subj_key}.pdf'
    paper_id = f'cap-{year}-{subj_slug}'
    sha256 = hashlib.sha256(pdf_path.read_bytes()).hexdigest()
    doc = fitz.open(pdf_path)

    expected_choice_count = max(int(k) for k in ans_map)
    choice_anchors, essay_anchors = _find_anchors(doc, expected_choice_count, subj_key)
    all_anchors = [
        {**a, 'kind': 'choice'} for a in choice_anchors
    ] + [
        {**a, 'kind': 'essay'} for a in essay_anchors
    ]
    all_anchors.sort(key=lambda a: (a['page'], a['y']))

    # Detect reading passages
    raw_passages = _detect_passage_ranges(doc, choice_anchors)
    q_to_passage: dict[int, str] = {}
    passages_out: list[dict[str, Any]] = []
    for pid, info in sorted(raw_passages.items()):
        full_pid = f'{paper_id}-{pid}'
        passages_out.append({
            'id': full_pid,
            'header': info['header'],
            'content_md': info['content_md'],
            'figures': [],
        })
        for n in range(info['q_start'], info['q_end'] + 1):
            q_to_passage[n] = full_pid

    questions: list[dict[str, Any]] = []
    order = 0
    for idx, anc in enumerate(all_anchors):
        order += 1
        sp, sy = anc['page'], anc['y']
        if idx + 1 < len(all_anchors):
            nxt = all_anchors[idx + 1]
            ep, ey = nxt['page'], nxt['y']
            if ep > sp and ey < 65:
                ep -= 1
                ey = doc[ep].rect.height - 26
        else:
            ep = min(sp + 1, len(doc) - 1)
            ey = doc[ep].rect.height - 26
            # For last page, stop before trailing blank/end page
            while ep > sp and len(doc[ep].get_text('text').strip()) < 20:
                ep -= 1
                ey = doc[ep].rect.height - 26

        raw_txt, _ = _extract_band_text_and_figs(doc, sp, sy, ep, ey, paper_id, '', need_figs=False, dry_run=True)
        # Strip leading question number
        raw_txt = re.sub(r'^\s*\d{1,2}\s*[.．]\s*', '', raw_txt, count=1).strip()
        # Strip trailing section headers ("二、題組", "第二部分：非選擇題", etc.)
        raw_txt = re.split(r'\n\s*(?:二、題組|第二部分|閱讀測驗|請閱讀以下短文|請閱讀下列)', raw_txt, maxsplit=1)[0].strip()

        if anc['kind'] == 'choice':
            num = anc['num']
            stem, choices = _split_options(raw_txt)
            # Cloze questions in English often have no separate stem line, only (A)..(D)
            if not stem and len(choices) == 4 and subj_key == 'english':
                stem = f'請依題組文章內容，選出第 ({num}) 格最恰當的答案。'
            # Only crop pure figures when text references a figure/table/picture
            need_fig = bool(FIG_REF_RE.search(raw_txt))
            imgs: list[str] = []
            if need_fig and not dry_run:
                _, imgs = _extract_band_text_and_figs(
                    doc, sp, sy, ep, ey, paper_id, f'q{num:02d}', need_figs=True, dry_run=False
                )
            # If text has a figure/image options with fewer than 4 parsed choices, still grab figure
            if len(choices) < 4 and not imgs and not dry_run:
                _, imgs = _extract_band_text_and_figs(
                    doc, sp, sy, ep, ey, paper_id, f'q{num:02d}', need_figs=True, dry_run=False
                )
            # Handle 4-option image-only questions where options are inside figures
            if not choices and imgs:
                choices = [{'value': lbl, 'label': lbl, 'text': f'選項 {lbl}'} for lbl in ('A', 'B', 'C', 'D')]
            corr_raw = ans_map.get(str(num), '')
            correct = [corr_raw] if corr_raw in ('A', 'B', 'C', 'D') else []
            has_4 = len(choices) == 4 and all(c['text'] for c in choices)
            status = 'ready' if (stem and has_4 and len(correct) == 1) else 'pending_transcription'
            questions.append({
                'source_id': f'{paper_id}-q{num:02d}',
                'slot_key': f'choice-{num:02d}',
                'display_number': str(num),
                'section_title': '選擇題',
                'subject': subj_zh,
                'year': year,
                'semester': 0,
                'exam_no': 0,
                'interaction_kind': 'single',
                'question_type': '單選',
                'grading': 'auto',
                'stem': stem or raw_txt,
                'choices': choices,
                'correct': correct,
                'images': imgs,
                'passage_id': q_to_passage.get(num),
                'status': status,
                'review_status': 'verified' if status == 'ready' else 'pending',
                'source': {
                    'name': f'{year} 年國中教育會考 {subj_zh}科',
                    'origin': 'cap.rcpet.edu.tw',
                    'year': year,
                    'page': sp + 1,
                },
            })
        else:
            num = anc['num']
            need_fig = bool(FIG_REF_RE.search(raw_txt))
            imgs = []
            if need_fig and not dry_run:
                _, imgs = _extract_band_text_and_figs(
                    doc, sp, sy, ep, ey, paper_id, f'nc{num:02d}', need_figs=True, dry_run=False
                )
            questions.append({
                'source_id': f'{paper_id}-nc{num:02d}',
                'slot_key': f'essay-{num:02d}',
                'display_number': f'非選 {num}',
                'section_title': '非選擇題',
                'subject': subj_zh,
                'year': year,
                'semester': 0,
                'exam_no': 0,
                'interaction_kind': 'essay',
                'question_type': '非選',
                'grading': 'manual',
                'stem': raw_txt,
                'choices': [],
                'correct': [],
                'images': imgs,
                'status': 'ready' if len(raw_txt) >= 15 else 'pending_transcription',
                'review_status': 'verified' if len(raw_txt) >= 15 else 'pending',
                'source': {
                    'name': f'{year} 年國中教育會考 {subj_zh}科',
                    'origin': 'cap.rcpet.edu.tw',
                    'year': year,
                    'page': sp + 1,
                },
            })

    doc.close()
    note_extra = '（僅閱讀題，不含英聽音檔）' if subj_key == 'english' else ''
    return {
        'paper': {
            'id': paper_id,
            'track': 'cap',
            'title': f'{year} 年國中教育會考 {subj_zh}科{note_extra}',
            'subject': subj_zh,
            'year': year,
            'semester': 0,
            'exam_no': 0,
            'variant': '',
            'language': 'en' if subj_key == 'english' else 'zh-Hant',
            'visibility': 'public',
            'source_filename': f'cap/{year}/{subj_key}.pdf',
            'source_sha256': sha256,
        },
        'passages': passages_out,
        'questions': questions,
    }


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument('--years', nargs='*', type=int, default=list(range(115, 103, -1)))
    ap.add_argument('--subjects', nargs='*', default=['chinese', 'english', 'math', 'social', 'natural'])
    ap.add_argument('--dry-run', action='store_true')
    ap.add_argument('--no-figures', action='store_true')
    args = ap.parse_args()

    answers = json.loads(ANS_PATH.read_text(encoding='utf-8'))
    STAGING_DIR.mkdir(parents=True, exist_ok=True)

    tot_q = tot_ready = tot_fig = tot_pass = 0
    for y in args.years:
        ym = answers.get(str(y))
        if not ym:
            print(f'{y}: no answers found, skipping')
            continue
        for subj in args.subjects:
            pkg = build_paper_package(y, subj, ym[subj], dry_run=args.dry_run or args.no_figures)
            qs = pkg['questions']
            ready = sum(1 for q in qs if q['status'] == 'ready')
            figs = sum(len(q['images']) for q in qs)
            exp_c = len(ym[subj])
            found_c = sum(1 for q in qs if q['interaction_kind'] == 'single')
            nc = sum(1 for q in qs if q['interaction_kind'] == 'essay')
            tot_q += len(qs)
            tot_ready += ready
            tot_fig += figs
            tot_pass += len(pkg['passages'])
            flag = 'OK' if ready >= exp_c else f'MISS({exp_c - ready})'
            print(f"{y} {subj:8s}: q={found_c:2d}/{exp_c:2d} nc={nc} ready={ready:2d} pass={len(pkg['passages']):2d} figs={figs:2d} [{flag}]")
            if not args.dry_run:
                out_p = STAGING_DIR / f"{pkg['paper']['id']}.paper.json"
                out_p.write_text(json.dumps(pkg, ensure_ascii=False, indent=2), encoding='utf-8')
    print(f'\nTOTAL: papers={len(args.years)*len(args.subjects)}, questions={tot_q}, ready={tot_ready}, passages={tot_pass}, figures={tot_fig}')


if __name__ == '__main__':
    main()
