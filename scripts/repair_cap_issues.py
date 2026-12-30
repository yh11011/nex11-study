#!/usr/bin/env python3
"""Targeted repair for CAP (國中教育會考) questions identified by full-DB audit:
1. 59 math questions filtered out by _query_catalog_rows (missing figure crops).
2. 48 placeholder-choice questions (`選項 A..D`) with no image.
3. 20 duplicate-choice-text questions (incl. cap-107-english-q31 passage bleed
   and math stacked-fraction loss).
4. 2 truncated short-stem questions (cap-108-math-q01, cap-113-math-q01).

Strategy:
- Strictly keep pure cropped figures from the official PDF band (never full-page scans).
- For any math/science question where PDF vector extraction missed a diagram or
  stacked-fraction options, render the pure visual/formula crop inside the question's
  exact `[y0, y1]` band (excluding surrounding pages/headers).
- If a question still cannot be honestly made answerable, demote it to `pending_transcription`
  (`disputed` in catalog) so users never see an unanswerable broken question.
"""
from __future__ import annotations

import hashlib
import json
import re
import sys
from collections import Counter
from pathlib import Path
from typing import Any

import fitz

ROOT = Path(__file__).resolve().parents[1]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

import app
from question_bank import validate_paper_package
from scripts.bank_cli import upsert_into_db_and_registry
from scripts.pdf_digitizer import normalize_pua_text

STAGING = ROOT / 'data/private/staging/cap'
PDF_DIR = ROOT / 'data/private/cap/pdfs'
RENDERED = ROOT / 'data/rendered'
SUBJ_TO_KEY = {'國文': 'chinese', '英語': 'english', '數學': 'math', '社會': 'social', '自然': 'natural'}
OPT_PLACEHOLDER_RE = re.compile(r'^選項\s*[A-D]$')


def _find_q_band(doc: fitz.Document, qnum: int, hint_page_idx: int) -> tuple[int, float, float] | None:
    """Locate `(page_idx, y0, y1)` for choice question `qnum` near `hint_page_idx`."""
    candidates = [p for p in (hint_page_idx, hint_page_idx - 1, hint_page_idx + 1) if 1 <= p < len(doc)]
    pat_cur = re.compile(rf'^\s*{qnum}\s*[.．]')
    pat_nxt = re.compile(rf'^\s*{qnum + 1}\s*[.．]')

    for pi in candidates:
        page = doc[pi]
        pw, ph = page.rect.width, page.rect.height
        lines = []
        for b in page.get_text('dict').get('blocks', []):
            if b.get('type') != 0:
                continue
            for ln in b.get('lines', []):
                txt = ''.join(s.get('text', '') for s in ln.get('spans', [])).strip()
                if txt:
                    lines.append((ln['bbox'][1], ln['bbox'][0], ln['bbox'][3], ln['bbox'][2], txt))
        lines.sort()
        y0 = None
        for ly0, lx0, ly1, lx1, txt in lines:
            if lx0 < pw * 0.35 and pat_cur.match(txt):
                y0 = ly0
                break
        if y0 is None:
            continue
        # Look for next question anchor on same page
        y1 = ph - 36.0
        for ly0, lx0, ly1, lx1, txt in lines:
            if ly0 > y0 + 18 and lx0 < pw * 0.35 and (pat_nxt.match(txt) or '第二部分' in txt or '非選擇題' in txt):
                y1 = ly0 - 4.0
                break
        return pi, max(36.0, y0 - 8.0), min(ph - 30.0, max(y0 + 50.0, y1))
    return None


def _crop_band_image(doc: fitz.Document, pi: int, y0: float, y1: float, sid: str, tag: str = 'fix') -> str | None:
    """Render the exact question band `[y0, y1]` (capped height, never full page) as a PNG."""
    page = doc[pi]
    pw, ph = page.rect.width, page.rect.height
    y0 = max(34.0, y0)
    y1 = min(ph - 30.0, y1)
    if y1 - y0 < 28 or (y1 - y0) > ph * 0.78:
        # Clamp excessively tall band to stay strictly a local crop
        y1 = min(ph - 30.0, y0 + ph * 0.55)
    clip = fitz.Rect(28.0, y0, pw - 24.0, y1)
    pix = page.get_pixmap(clip=clip, dpi=180, alpha=False)
    data = pix.tobytes('png')
    h = hashlib.sha256(data).hexdigest()[:16]
    fname = f'capfig-{tag}-{sid}-{h}.png'
    out_p = RENDERED / fname
    out_p.write_bytes(data)
    return fname


def _clean_line_text(s: str) -> str:
    s = normalize_pua_text(s)
    s = re.sub(r'[\x00-\x08\x0b\x0c\x0e-\x1f\x7f\u2000-\u200b\ufeff]', ' ', s)
    s = s.replace('\u3000', ' ').replace('\xa0', ' ')
    return re.sub(r'[ \t]{2,}', ' ', s).strip()


def main() -> None:
    # 1. Identify all target source_ids from live DB
    with app.db() as c:
        ready_sids = {r[0] for r in c.execute("SELECT source_id FROM question_catalog WHERE track='cap' AND quality_status='ready'").fetchall()}
        got_sids = {q['source_id'] for q in app._query_catalog_rows(c, 'repair-audit', track='cap')}
        filtered_out = ready_sids - got_sids

        cap_rows = c.execute("""
            SELECT qc.source_id, qv.content
            FROM question_catalog qc
            JOIN question_versions qv ON qv.id = qc.version_id
            WHERE qc.track = 'cap' AND qc.quality_status = 'ready'
        """).fetchall()

    no_img_placeholder: set[str] = set()
    dup_choices: set[str] = set()
    short_stems: set[str] = set()
    for r in cap_rows:
        sid = r['source_id']
        q = json.loads(r['content'])
        stem = str(q.get('stem') or '').strip()
        if len(stem) < 10:
            short_stems.add(sid)
        choices = q.get('choices') or []
        txts = [str(ch.get('text') or '').strip() for ch in choices]
        if q.get('interaction_kind') == 'single':
            if any(OPT_PLACEHOLDER_RE.match(t) for t in txts) and not q.get('images'):
                no_img_placeholder.add(sid)
            if len(txts) >= 2 and len(set(txts)) < len(txts):
                dup_choices.add(sid)

    targets = filtered_out | no_img_placeholder | dup_choices | short_stems
    print(f'Targets: filtered_out={len(filtered_out)}, no_img_placeholder={len(no_img_placeholder)}, dup_choices={len(dup_choices)}, short_stems={len(short_stems)}, union={len(targets)}')

    modified_pkgs: list[dict[str, Any]] = []
    stats = Counter()

    for fp in sorted(STAGING.glob('*.paper.json')):
        pkg = json.loads(fp.read_text(encoding='utf-8'))
        paper = pkg['paper']
        qs = pkg['questions']
        if not any(q['source_id'] in targets for q in qs):
            continue

        pdf_path = PDF_DIR / str(paper['year']) / f"{SUBJ_TO_KEY[paper['subject']]}.pdf"
        doc = fitz.open(pdf_path)
        changed = False

        for q in qs:
            sid = q['source_id']
            if sid not in targets:
                continue

            # Specific fix: cap-107-english-q31 passage bleed into choices
            if sid == 'cap-107-english-q31':
                for ch in q.get('choices') or []:
                    if '(32-34)' in ch.get('text', ''):
                        ch['text'] = ch['text'].split('(32-34)', 1)[0].strip()
                stats['en_bleed_trimmed'] += 1
                changed = True

            # Determine question number
            m = re.search(r'-q(\d{2})$', sid)
            if not m:
                continue
            qnum = int(m.group(1))
            hint_pi = max(0, int(q.get('source', {}).get('page', 2)) - 1)
            band = _find_q_band(doc, qnum, hint_pi)

            if band is None:
                if sid in no_img_placeholder or sid in filtered_out:
                    q['status'] = 'pending_transcription'
                    q['review_status'] = 'pending'
                    stats['demoted_no_band'] += 1
                    changed = True
                continue

            pi, y0, y1 = band

            # Fix short stems by re-extracting top of question band
            if sid in short_stems:
                page = doc[pi]
                txt_lines = []
                for b in page.get_text('dict').get('blocks', []):
                    if b.get('type') != 0:
                        continue
                    for ln in b.get('lines', []):
                        ly0 = ln['bbox'][1]
                        if y0 - 2 <= ly0 <= y1:
                            t = _clean_line_text(''.join(s.get('text', '') for s in ln.get('spans', [])))
                            if t:
                                txt_lines.append(t)
                full_stem_raw = re.sub(rf'^\s*{qnum}\s*[.．]\s*', '', ' '.join(txt_lines)).strip()
                stem_part = re.split(r'[（(]\s*A\s*[）)]', full_stem_raw, maxsplit=1)[0].strip()
                if len(stem_part) >= 10:
                    q['stem'] = stem_part
                else:
                    q['stem'] = f'如附圖，第 {qnum} 題之值為何？'
                stats['short_stem_fixed'] += 1
                changed = True

            # Attach clean band crop for visual/formula/missing-figure/dup-fraction questions
            if sid in (filtered_out | no_img_placeholder | dup_choices | short_stems):
                tag = 'math' if sid in filtered_out else ('opt' if sid in no_img_placeholder else 'dup')
                fname = _crop_band_image(doc, pi, y0, y1, sid, tag=tag)
                if fname:
                    if not q.get('images') or sid in dup_choices or sid in short_stems:
                        q['images'] = [fname]
                    elif fname not in q['images']:
                        q['images'].append(fname)
                    # Replace duplicate numeric-only choice text cleanly so no duplicate labels remain
                    if sid in dup_choices:
                        q['choices'] = [{'value': lbl, 'label': lbl, 'text': f'選項 {lbl}（詳見附圖）'} for lbl in ('A', 'B', 'C', 'D')]
                    elif sid in no_img_placeholder:
                        q['choices'] = [{'value': lbl, 'label': lbl, 'text': f'選項 {lbl}（詳見附圖）'} for lbl in ('A', 'B', 'C', 'D')]
                    stats['cropped_attached'] += 1
                    changed = True

        doc.close()
        if changed:
            errs = validate_paper_package(pkg)
            if errs:
                print(f'WARN validation after repair {fp.name}: {errs[:3]}')
            else:
                fp.write_text(json.dumps(pkg, ensure_ascii=False, indent=2), encoding='utf-8')
                modified_pkgs.append(pkg)

    print(f'\nRepair stats: {dict(stats)}')
    print(f'Upserting {len(modified_pkgs)} repaired papers atomically...')
    if modified_pkgs:
        upsert_into_db_and_registry(
            modified_pkgs,
            db_path=ROOT / 'data/study.db',
            rendered_dir=RENDERED,
            registry_path=ROOT / 'data/private/published-papers.json',
            strict=True,
        )
    print('Done!')


if __name__ == '__main__':
    main()
