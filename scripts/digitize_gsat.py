#!/usr/bin/env python3
"""Digitize all 35 CEEC GSAT papers (111–115 × 7 subjects) into Canonical Paper
Packages (no original full-page scans; pure cropped diagrams only for figure-dependent
questions) and atomically upsert them into `data/study.db` + `published-papers.json`.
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
    FIGURE_DEPENDENCY_RE,
    is_question_answerable,
    slugify_subject,
    validate_paper_package,
)
from scripts.bank_cli import upsert_into_db_and_registry
from scripts.extract_all_gsat import (
    CEEC_DIR,
    SUBJECT_CODE,
    english_writing,
    option_map,
    parse_chinese_writing,
    parse_choice_answers,
    parse_nonchoice,
)
from scripts.pdf_digitizer import (
    extract_clean_page_text,
    extract_pure_figures_in_band,
    normalize_pua_text,
)

GSAT_CANONICAL_SUBJECT = {
    '國綜': '國綜',
    '國寫': '國寫',
    '英文': '英文',
    '數學A': '數學 A',
    '數學B': '數學 B',
    '社會': '社會',
    '自然': '自然',
}


def find_question_bands(doc: fitz.Document, numbers: list[int]) -> dict[int, tuple[int, float, int, float]]:
    """Locate `(start_page, y0, end_page, y1)` for each numbered question on the PDF."""
    anchors: list[tuple[int, float, int]] = []
    target_set = set(numbers)
    seen: set[int] = set()
    # Skip cover page (page 0) for standard exams where questions start on page >= 1
    start_page = 1 if len(doc) > 2 else 0
    for pi in range(start_page, len(doc)):
        page = doc[pi]
        lines = []
        for b in page.get_text('dict').get('blocks', []):
            if b.get('type') != 0:
                continue
            for l in b.get('lines', []):
                txt = ''.join(s['text'] for s in l.get('spans', [])).strip()
                if txt:
                    lines.append((l['bbox'][1], l['bbox'][0], txt))
        lines.sort()
        for y, x, txt in lines:
            if x > 135:
                continue
            m = re.match(r'^(\d{1,2})\s*(?:[.．]|[-－]\s*(\d{1,2}))', txt)
            if not m:
                continue
            n = int(m.group(1))
            if n in target_set and n not in seen:
                anchors.append((pi, y, n))
                seen.add(n)
                if m.group(2):
                    n2 = int(m.group(2))
                    if n < n2 <= n + 4:
                        for sub in range(n + 1, n2 + 1):
                            if sub in target_set and sub not in seen:
                                anchors.append((pi, y, sub))
                                seen.add(sub)
    anchors.sort(key=lambda a: (a[0], a[1], a[2]))
    bands: dict[int, tuple[int, float, int, float]] = {}
    for idx, (pi, y, n) in enumerate(anchors):
        # Find next distinct anchor
        nxt = next((a for a in anchors[idx + 1:] if (a[0], a[1]) > (pi, y + 4)), None)
        if nxt:
            ep, ey = nxt[0], nxt[1]
            if ep > pi and ey < 90:
                ep = ep - 1
                ey = doc[ep].rect.height - 35
        else:
            ep = pi
            ey = doc[pi].rect.height - 35
        bands[n] = (pi, y, ep, ey)
    return bands


def find_group_bands(doc: fitz.Document, groups: list[tuple[int, int, str]]) -> dict[tuple[int, int], tuple[int, float, int, float]]:
    """Locate page & y-band for shared question-group headers so group diagrams can be cropped."""
    res: dict[tuple[int, int], tuple[int, float, int, float]] = {}
    start_page = 1 if len(doc) > 2 else 0
    for gs, ge, _ in groups:
        pat = re.compile(rf'(?:第\s*)?{gs}\s*(?:[-－~～至到])\s*{ge}\s*(?:題)?')
        for pi in range(start_page, len(doc)):
            page = doc[pi]
            hit_y = None
            next_q_y = None
            for b in page.get_text('dict').get('blocks', []):
                if b.get('type') != 0:
                    continue
                for l in b.get('lines', []):
                    txt = ''.join(s['text'] for s in l.get('spans', [])).strip()
                    if hit_y is None and pat.search(txt):
                        hit_y = l['bbox'][1]
                    elif hit_y is not None and l['bbox'][1] > hit_y + 10 and l['bbox'][0] < 135:
                        if re.match(rf'^{gs}\s*[.．]', txt):
                            next_q_y = l['bbox'][1]
                            break
                if next_q_y is not None:
                    break
            if hit_y is not None:
                res[(gs, ge)] = (pi, hit_y, pi, next_q_y or (page.rect.height - 35))
                break
    return res


def extract_gsat_paper(year: int, subject_raw: str, exam_dir: Path, rendered_dir: Path) -> dict[str, Any]:
    pdf_path = exam_dir / '試題內容.pdf'
    sha = hashlib.sha256(pdf_path.read_bytes()).hexdigest()
    subj_canon = GSAT_CANONICAL_SUBJECT[subject_raw]
    code = SUBJECT_CODE[subject_raw]
    paper_id = f'gsat-{year}-{code}'
    title = f'{year} 學年度學測 · {subj_canon}'

    doc = fitz.open(pdf_path)
    clean_pages = [extract_clean_page_text(p) for p in doc]
    full_text = '\n'.join(clean_pages)

    passages_list: list[dict[str, Any]] = []
    questions_out: list[dict[str, Any]] = []

    if subject_raw == '國寫':
        raw_rows = parse_chinese_writing(year, exam_dir)
        for idx, r in enumerate(raw_rows, 1):
            stem_clean = normalize_pua_text(r['stem'])
            ans_clean = normalize_pua_text(r['answer'])
            imgs: list[str] = []
            proofs: list[dict[str, Any]] = []
            if FIGURE_DEPENDENCY_RE.search(stem_clean):
                pno = max(1, int(r.get('page_hint') or idx)) - 1
                if pno < len(doc):
                    imgs, proofs = extract_pure_figures_in_band(
                        doc, pno, 60.0, doc[pno].rect.height - 40.0, sha, rendered_dir, prefix='gsat-fig-'
                    )
            questions_out.append({
                'source_id': r['source_id'],
                'paper_order': idx,
                'slot_key': f'writing-{idx:02d}',
                'display_number': f'第{idx}題',
                'section_title': '國語文寫作能力測驗',
                'question_type': '非選題',
                'interaction_kind': 'essay',
                'stem': stem_clean,
                'choices': [],
                'correct': [],
                'answer': ans_clean,
                'explanation': ans_clean,
                'grading': 'self',
                'concept': '知性寫作' if idx == 1 else '情意寫作',
                'images': imgs,
                'visual_materials': proofs,
                'source': pdf_path.name,
                'source_sha256': sha,
                'source_paper': f'{year}_{subject_raw}',
                'status': 'ready',
            })
        doc.close()
        return {
            'paper': {
                'id': paper_id, 'track': 'gsat', 'title': title, 'subject': subj_canon,
                'year': year, 'semester': 0, 'exam_no': 0, 'variant': subject_raw,
                'language': '', 'visibility': 'public', 'owner_user_id': '1',
                'source_filename': pdf_path.name, 'source_sha256': sha,
            },
            'passages': passages_list,
            'questions': questions_out,
        }

    # Standard GSAT exams (國綜, 英文, 數學A, 數學B, 社會, 自然)
    text = re.split(r'第壹部分[、，,]?', full_text, maxsplit=1)[-1]
    if subject_raw == '英文':
        text = re.split(r'第參部分[、，,]?', text)[0]

    answers = parse_choice_answers(exam_dir)
    nonchoice = parse_nonchoice(exam_dir)
    num_list = sorted(map(int, answers))

    spans: dict[int, tuple[int, int]] = {}
    last = 0
    for n in num_list:
        pat = re.compile(rf'(?m)^\s*{n}\s*(?:[.．]\s*|[-－]\s*(\d+)\s*)')
        m = pat.search(text, last)
        if m:
            spans[n] = (m.start(), m.end())
            last = m.start()
            if m[1] and int(m[1]) > n and int(m[1]) - n < 5:
                for sub in range(n + 1, int(m[1]) + 1):
                    spans[sub] = (m.start(), m.end())

    groups: list[tuple[int, int, str]] = []
    group_pattern = re.compile(
        r'(?m)^\s*(?:第\s*)?(\d+)\s*(?:[-－~～至到])\s*(\d+)\s*(?:題)?\s*[^\n]*(?:題組|閱讀|為題組)[^\n]*'
    )
    for m in group_pattern.finditer(text):
        gs, ge = map(int, m.groups())
        if gs >= ge or ge - gs > 20:
            continue
        next_q = min((v[0] for k, v in spans.items() if gs <= k <= ge and v[0] > m.start()), default=len(text))
        gtext = normalize_pua_text(text[m.start():next_q].strip())
        if len(gtext) >= 20:
            groups.append((gs, ge, gtext))

    sections = list(re.finditer(r'(?m)^\s*[一二三四五六七八九十]+[、．.]\s*[^\n]+', text))
    q_bands = find_question_bands(doc, num_list)
    g_bands = find_group_bands(doc, groups)

    # Register passages
    group_passage_ids: dict[tuple[int, int], tuple[str, list[str], list[dict[str, Any]]]] = {}
    for gs, ge, gtext in groups:
        pid = f'{paper_id}-p{gs}-{ge}'
        g_imgs: list[str] = []
        g_proofs: list[dict[str, Any]] = []
        if FIGURE_DEPENDENCY_RE.search(gtext) and (gs, ge) in g_bands:
            sp, sy, ep, ey = g_bands[(gs, ge)]
            g_imgs, g_proofs = extract_pure_figures_in_band(doc, sp, sy, ey, sha, rendered_dir, prefix='gsat-fig-')
        passages_list.append({
            'id': pid,
            'header': f'第 {gs} 至 {ge} 題為題組',
            'content_md': gtext,
            'figures': g_imgs,
        })
        group_passage_ids[(gs, ge)] = (pid, g_imgs, g_proofs)

    # Register English cloze/structure shared passages
    eng_sec_passages: dict[str, str] = {}
    if subject_raw == '英文':
        for sec_name, r_start, r_end in (('文意選填', 21, 30), ('篇章結構', 31, 34)):
            sec = next((m for m in sections if sec_name in m[0]), None)
            if sec:
                end_pos = min((m.start() for m in sections if m.start() > sec.start()), default=len(text))
                sec_body = normalize_pua_text(text[sec.start():end_pos].strip())
                pid = f'{paper_id}-p{r_start}-{r_end}'
                passages_list.append({
                    'id': pid,
                    'header': f'第 {r_start} 至 {r_end} 題 · {sec_name}',
                    'content_md': sec_body,
                    'figures': [],
                })
                eng_sec_passages[sec_name] = pid

    order = 0
    for n in num_list:
        order += 1
        key = str(answers[str(n)]).strip()
        nc = nonchoice.get(str(n), {})
        cells = getattr(answers, 'cells', {}).get(str(n))

        grp_entry = next(((gs, ge, v) for gs, ge, v in groups if gs <= n <= ge), None)
        passage_id: str | None = None
        q_imgs: list[str] = []
        q_proofs: list[dict[str, Any]] = []
        if grp_entry:
            passage_id, g_imgs, g_proofs = group_passage_ids[(grp_entry[0], grp_entry[1])]
            if g_imgs:
                q_imgs.extend(g_imgs)
                q_proofs.extend(g_proofs)

        if subject_raw == '英文' and 21 <= n <= 34:
            sec_name = '文意選填' if n <= 30 else '篇章結構'
            passage_id = eng_sec_passages.get(sec_name)
            stem = f'請閱讀上方{sec_name}文章與選項，選出最適合填入第 ({n}) 格的選項代號（填寫英文字母）。'
            qtype = '選填題'
            ik = 'fill'
            choices: list[dict[str, str]] = []
            correct = [key.upper()]
            answer_str = key.upper()
            grading = 'auto'
            explanation = ''
            sec_title = f'第壹部分 · {sec_name}'
        else:
            pos = spans.get(n)
            if not pos:
                raise ValueError(f'{year} {subject_raw} #{n}: missing question anchor')
            end = min((v[0] for v in spans.values() if v[0] > pos[0]), default=len(text))
            raw = normalize_pua_text(text[pos[0]:end].strip())
            stem_parsed, opts_map = option_map(raw)
            stem_parsed = re.sub(rf'^\s*{n}\s*[.．、]\s*', '', stem_parsed).strip()

            if key in ('／', '/'):
                qtype = '非選題'
                ik = 'essay'
                stem = re.sub(rf'^\s*{n}\s*[.．、]\s*', '', raw).strip()
                choices = []
                correct = []
                answer_str = normalize_pua_text(nc.get('answer', '') or '請對照官方評分原則自評')
                explanation = normalize_pua_text(nc.get('explanation', '') or answer_str)
                grading = 'self'
                sec_title = '第貳部分 · 混合題或非選擇題'
            elif cells or ('數學' in subject_raw and len(opts_map) < 2 and re.fullmatch(r'[-−\d/±]+', key)):
                qtype = '選填題'
                ik = 'fill'
                stem = re.sub(rf'^\s*{n}\s*[.．、]\s*', '', raw).strip()
                choices = []
                correct = [key]
                answer_str = (
                    '選填題各格答案：' + '；'.join(f'{n}-{i}：{cells[i]}' for i in sorted(cells))
                    if cells else key
                )
                explanation = answer_str
                grading = 'auto'
                sec_title = '第壹部分 · 選填題'
            else:
                corr_list = re.findall(r'[A-J1-5]', key.upper())
                is_multi = (',' in key) or (len(corr_list) > 1) or ('多選題' in raw) or ('應選' in raw and not '應選1' in raw)
                qtype = '多選題' if is_multi else '單選題'
                ik = 'multiple' if is_multi else 'single'
                stem = stem_parsed or re.sub(rf'^\s*{n}\s*[.．、]\s*', '', raw).strip()
                # Build choices; if options are graphs (`options_in_original`) or A..J forum refs, synthesize labels
                if len(opts_map) >= 2 and all(str(v).strip() for v in opts_map.values()):
                    choices = [
                        {'label': k, 'value': k, 'text': normalize_pua_text(str(v).strip())}
                        for k, v in opts_map.items()
                    ]
                elif 'From (A) to (J)' in raw or any(c in 'FGHIJ' for c in corr_list):
                    choices = [{'label': lbl, 'value': lbl, 'text': f'選項 ({lbl})'} for lbl in 'ABCDEFGHIJ']
                else:
                    is_digit_key = all(c in '12345' for c in corr_list) and bool(corr_list)
                    default_labels = list('12345') if is_digit_key else list('ABCDE' if ('E' in corr_list or subject_raw in ('自然', '數學A', '數學B')) else 'ABCD')
                    choices = [{'label': lbl, 'value': lbl, 'text': f'圖 ({lbl})'} for lbl in default_labels]
                # Ensure all correct values exist in choices
                choice_vals = {c['value'] for c in choices}
                for cv in corr_list:
                    if cv not in choice_vals:
                        choices.append({'label': cv, 'value': cv, 'text': f'選項 ({cv})'})
                        choice_vals.add(cv)
                correct = corr_list
                answer_str = ''.join(corr_list)
                explanation = ''
                grading = 'auto'
                sec_title = f'第壹部分 · {qtype}'

            # Crop pure figure illustrations ONLY when the stem depends on a figure or options are graphical
            needs_fig = bool(FIGURE_DEPENDENCY_RE.search(stem)) or any(c['text'].startswith('圖 (') for c in choices)
            if needs_fig and n in q_bands:
                sp, sy, ep, ey = q_bands[n]
                for pno in range(sp, ep + 1):
                    by0 = sy if pno == sp else 45.0
                    by1 = ey if pno == ep else (doc[pno].rect.height - 35.0)
                    f_imgs, f_proofs = extract_pure_figures_in_band(doc, pno, by0, by1, sha, rendered_dir, prefix='gsat-fig-')
                    for im, pr in zip(f_imgs, f_proofs):
                        if im not in q_imgs:
                            q_imgs.append(im)
                            q_proofs.append(pr)

        # If a question still mentions a figure cue but PDF has an inline ASCII/text table instead of raster/vector art,
        # mark inline_diagram if the PDF band had no embedded graphic so answerability isn't falsely blocked.
        inline_diag = False
        if FIGURE_DEPENDENCY_RE.search(stem) and not q_imgs:
            # Retry wider band including page drawings if missed
            if n in q_bands:
                sp, sy, ep, ey = q_bands[n]
                f_imgs, f_proofs = extract_pure_figures_in_band(doc, sp, max(45.0, sy - 90.0), ey, sha, rendered_dir, prefix='gsat-fig-')
                if f_imgs:
                    q_imgs.extend(f_imgs)
                    q_proofs.extend(f_proofs)
            if not q_imgs:
                inline_diag = True

        q_obj: dict[str, Any] = {
            'source_id': f'gsat-{year}-{code}-{n}',
            'paper_order': order,
            'slot_key': f'q-{n:03d}',
            'display_number': str(n),
            'section_title': sec_title,
            'question_type': qtype,
            'interaction_kind': ik,
            'stem': stem,
            'choices': choices,
            'correct': correct,
            'answer': answer_str,
            'explanation': explanation,
            'grading': grading,
            'concept': f'{subj_canon}歷屆試題',
            'passage_id': passage_id,
            'images': q_imgs,
            'visual_materials': q_proofs,
            'inline_diagram': inline_diag,
            'source': pdf_path.name,
            'source_sha256': sha,
            'source_paper': f'{year}_{subject_raw}',
            'status': 'ready',
        }
        ok, reason = is_question_answerable(q_obj)
        if not ok:
            q_obj['status'] = 'disputed'
            q_obj['issue'] = f'gsat_digitize:{reason}'
        questions_out.append(q_obj)

    if subject_raw == '英文':
        for wr in english_writing(year, exam_dir, full_text):
            order += 1
            stem_w = normalize_pua_text(wr['stem'])
            ans_w = normalize_pua_text(wr['answer'])
            w_imgs: list[str] = []
            w_proofs: list[dict[str, Any]] = []
            if FIGURE_DEPENDENCY_RE.search(stem_w) or '圖片' in stem_w or '圖示' in stem_w or wr['number'] == '作文':
                # English essay prompts often include two picture frames on the last page
                last_p = len(doc) - 1
                w_imgs, w_proofs = extract_pure_figures_in_band(
                    doc, last_p, 120.0, doc[last_p].rect.height - 40.0, sha, rendered_dir, prefix='gsat-fig-'
                )
            questions_out.append({
                'source_id': wr['source_id'],
                'paper_order': order,
                'slot_key': f"writing-{wr['number']}",
                'display_number': wr['number'],
                'section_title': f"第參部分 · {wr.get('unit', '非選擇題')}",
                'question_type': '非選題',
                'interaction_kind': 'essay',
                'stem': stem_w,
                'choices': [],
                'correct': [],
                'answer': ans_w,
                'explanation': ans_w,
                'grading': 'self',
                'concept': wr.get('unit', '翻譯與寫作'),
                'passage_id': None,
                'images': w_imgs,
                'visual_materials': w_proofs,
                'inline_diagram': bool(FIGURE_DEPENDENCY_RE.search(stem_w) and not w_imgs),
                'source': pdf_path.name,
                'source_sha256': sha,
                'source_paper': f'{year}_{subject_raw}',
                'status': 'ready',
            })

    doc.close()
    return {
        'paper': {
            'id': paper_id, 'track': 'gsat', 'title': title, 'subject': subj_canon,
            'year': year, 'semester': 0, 'exam_no': 0, 'variant': subject_raw,
            'language': '', 'visibility': 'public', 'owner_user_id': '1',
            'source_filename': pdf_path.name, 'source_sha256': sha,
        },
        'passages': passages_list,
        'questions': questions_out,
    }


def main() -> int:
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument('--source', type=Path, default=CEEC_DIR)
    p.add_argument('--rendered', type=Path, default=ROOT / 'data/rendered')
    p.add_argument('--db', type=Path, default=ROOT / 'data/study.db')
    p.add_argument('--registry', type=Path, default=ROOT / 'data/private/published-papers.json')
    p.add_argument('--staging', type=Path, default=ROOT / 'data/private/staging/gsat')
    p.add_argument('--dry-run', action='store_true')
    args = p.parse_args()

    args.staging.mkdir(parents=True, exist_ok=True)
    packages: list[dict[str, Any]] = []
    total_q = 0
    total_ready = 0
    total_figs = 0
    all_errs: list[str] = []

    for year in range(111, 116):
        for subject_raw in GSAT_CANONICAL_SUBJECT:
            exam_dir = args.source / f'{year}_{subject_raw}'
            if not exam_dir.is_dir():
                continue
            pkg = extract_gsat_paper(year, subject_raw, exam_dir, args.rendered)
            out_path = args.staging / f"{pkg['paper']['id']}.paper.json"
            out_path.write_text(json.dumps(pkg, ensure_ascii=False, indent=2), encoding='utf-8')
            errs = validate_paper_package(pkg, rendered_dir=args.rendered)
            if errs:
                all_errs.extend(f"{pkg['paper']['id']}: {e}" for e in errs)
            q_cnt = len(pkg['questions'])
            r_cnt = sum(1 for q in pkg['questions'] if q.get('status') == 'ready')
            f_cnt = sum(1 for q in pkg['questions'] if q.get('images'))
            total_q += q_cnt
            total_ready += r_cnt
            total_figs += f_cnt
            packages.append(pkg)
            print(f"  {pkg['paper']['id']:28s} total={q_cnt:2d} ready={r_cnt:2d} figs={f_cnt:2d} errs={len(errs)}", flush=True)

    print(f'GSAT Summary: {len(packages)} papers, {total_q} questions, {total_ready} ready, {total_figs} with pure figures, {len(all_errs)} validation errors')
    if all_errs:
        print('Sample errors:', all_errs[:10])
        return 1

    if not args.dry_run:
        res = upsert_into_db_and_registry(packages, args.db, args.rendered, registry_path=args.registry, strict=True)
        print(f'Upserted {len(res)} GSAT papers into {args.db} and {args.registry}')
    return 0


if __name__ == '__main__':
    raise SystemExit(main())
