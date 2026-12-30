"""Unified, normalized question bank index, paper ordering, and single-paper upsert.

Architecture:
- `question_versions` remains the immutable historical payload store referenced by
  user `attempts`, `drafts`, `session_positions`, and `question_feedbacks`.
- `exam_papers`, `question_passages`, `question_catalog`, `taxonomy_tags`,
  `question_tag_links`, and `question_fts` form the normalized, indexed query layer
  for fast multi-dimensional filtering, full-paper ordered sessions, and atomic
  single-paper upserts (`upsert_paper_package`).
"""
from __future__ import annotations

import hashlib
import json
import os
import re
import time
import unicodedata
from pathlib import Path
from typing import Any

from curriculum_units import COMPILED as CURRICULUM_COMPILED, UNITS as CURRICULUM_UNITS, classify as classify_curriculum
from scripts.audit_question_db import audit_question
from scripts.question_quality import quality_problem

ROOT = Path(__file__).resolve().parent
_UNIT_NAME_BY_ID = {u['id']: u['name'] for u in CURRICULUM_UNITS}

# Tables that hold regenerable catalog/index metadata (never user work).
CATALOG_TABLES = (
    'questions',
    'question_versions',
    'curriculum_units',
    'question_units',
    'exam_papers',
    'question_passages',
    'question_catalog',
    'taxonomy_tags',
    'question_tag_links',
    'question_fts',
    'question_fts_data',
    'question_fts_idx',
    'question_fts_content',
    'question_fts_docsize',
    'question_fts_config',
    'gsat_questions',
    'sqlite_sequence',
)

FIGURE_DEPENDENCY_RE = re.compile(
    r'如圖|附圖|見圖|下圖|右圖|左圖|圖[一二三四五六七八九十\d]|圖\s*[（(][一二三四五六七八九十\d甲乙丙丁]+[）)]|坐標圖|曲線圖|示意圖'
)
PUA_CHAR_RE = re.compile(r'[\ue000-\uf8ff]')
PLACEHOLDER_PROMPT_RE = re.compile(r'請依原題作答|請依下方原卷作答|來源逐題文字不完整|來源文字不完整')
ANSWER_LEAK_RE = re.compile(r'參考答案|試題答案|試題詳解|簡答對照表')

BIOLOGY_RULES = [
    ('細胞構造與生理', r'細胞膜|胞器|粒線體|葉綠體|核糖體|高基氏體|內質網|有絲分裂|減數分裂|細胞週期|ATP|酵素'),
    ('遺傳與分子生物', r'DNA|RNA|轉錄|轉譯|基因|染色體|孟德爾|等位基因|性聯遺傳|突變|重組DNA|PCR|基因轉殖'),
    ('演化與生物多樣性', r'天擇|演化|物種形成|親緣關係|病毒|原核生物|真菌|生物多樣性'),
    ('植物構造與生理', r'維管束|木質部|韌皮部|光合作用|卡爾文循環|光反應|蒸散作用|植物激素|向光性'),
    ('動物構造與生理', r'循環系統|消化|呼吸運動|排泄|神經元|內分泌|免疫|抗體|疫苗|恆定性'),
    ('生態與環境', r'生態系|食物網|能量塔|碳循環|氮循環|族群|群集|消長|外來種'),
]
COMPILED_BIOLOGY = [(name, re.compile(pat, re.I)) for name, pat in BIOLOGY_RULES]

GSAT_SUBJECT_TITLES = {
    '國綜': '國語文綜合能力',
    '國寫': '國語文寫作能力',
    '英文': '英文',
    '數學A': '數學 A',
    '數學 A': '數學 A',
    '數學B': '數學 B',
    '數學 B': '數學 B',
    '社會': '社會（歷史／地理／公民）',
    '自然': '自然（物理／化學／生物／地科）',
}


def init_bank_schema(conn) -> None:
    conn.executescript('''
    CREATE INDEX IF NOT EXISTS idx_qv_source_id ON question_versions(source_id);
    CREATE TABLE IF NOT EXISTS exam_papers (
      id TEXT PRIMARY KEY,
      track TEXT NOT NULL CHECK(track IN ('term', 'gsat', 'apcs', 'motorcycle', 'cap')),
      title TEXT NOT NULL,
      subject TEXT NOT NULL,
      year INTEGER NOT NULL DEFAULT 0,
      semester INTEGER NOT NULL DEFAULT 0,
      exam_no INTEGER NOT NULL DEFAULT 0,
      variant TEXT NOT NULL DEFAULT '',
      language TEXT NOT NULL DEFAULT '',
      visibility TEXT NOT NULL DEFAULT 'public' CHECK(visibility IN ('public', 'owner')),
      owner_user_id TEXT NOT NULL DEFAULT '',
      source_filename TEXT NOT NULL DEFAULT '',
      source_sha256 TEXT NOT NULL DEFAULT '',
      question_count INTEGER NOT NULL DEFAULT 0,
      ready_count INTEGER NOT NULL DEFAULT 0,
      updated_at REAL NOT NULL
    );
    CREATE INDEX IF NOT EXISTS idx_exam_papers_lookup
      ON exam_papers(track, subject, year DESC, semester, exam_no);

    CREATE TABLE IF NOT EXISTS question_passages (
      id TEXT PRIMARY KEY,
      paper_id TEXT REFERENCES exam_papers(id) ON DELETE CASCADE,
      header TEXT NOT NULL DEFAULT '',
      content_md TEXT NOT NULL,
      figures_json TEXT NOT NULL DEFAULT '[]'
    );
    CREATE INDEX IF NOT EXISTS idx_passages_paper ON question_passages(paper_id);

    CREATE TABLE IF NOT EXISTS question_catalog (
      source_id TEXT PRIMARY KEY,
      version_id TEXT NOT NULL REFERENCES question_versions(id),
      track TEXT NOT NULL CHECK(track IN ('term', 'gsat', 'apcs', 'motorcycle', 'cap')),
      paper_id TEXT REFERENCES exam_papers(id),
      paper_order INTEGER NOT NULL DEFAULT 0,
      slot_key TEXT,
      section_title TEXT NOT NULL DEFAULT '',
      display_number TEXT NOT NULL DEFAULT '',
      subject TEXT NOT NULL,
      sub_subject TEXT NOT NULL DEFAULT '',
      year INTEGER NOT NULL DEFAULT 0,
      semester INTEGER NOT NULL DEFAULT 0,
      exam_no INTEGER NOT NULL DEFAULT 0,
      language TEXT NOT NULL DEFAULT '',
      interaction_kind TEXT NOT NULL CHECK(interaction_kind IN ('single', 'multiple', 'fill', 'essay')),
      question_type TEXT NOT NULL DEFAULT '',
      grading TEXT NOT NULL DEFAULT 'auto',
      difficulty INTEGER,
      concept TEXT NOT NULL DEFAULT '',
      passage_id TEXT REFERENCES question_passages(id),
      has_figure INTEGER NOT NULL DEFAULT 0,
      review_status TEXT NOT NULL DEFAULT 'pending',
      quality_status TEXT NOT NULL CHECK(quality_status IN ('ready', 'disputed')),
      block_reason TEXT NOT NULL DEFAULT '',
      visibility TEXT NOT NULL DEFAULT 'public' CHECK(visibility IN ('public', 'owner')),
      owner_user_id TEXT NOT NULL DEFAULT '',
      catalog_seq INTEGER NOT NULL DEFAULT 0,
      updated_at REAL NOT NULL,
      UNIQUE(paper_id, slot_key)
    );
    CREATE INDEX IF NOT EXISTS idx_qcat_filter
      ON question_catalog(track, quality_status, subject, year, semester, exam_no, catalog_seq);
    CREATE INDEX IF NOT EXISTS idx_qcat_paper_order
      ON question_catalog(paper_id, quality_status, paper_order);
    CREATE INDEX IF NOT EXISTS idx_qcat_kind_diff
      ON question_catalog(track, quality_status, interaction_kind, difficulty);
    CREATE INDEX IF NOT EXISTS idx_qcat_sub_subject
      ON question_catalog(track, quality_status, sub_subject);

    CREATE TABLE IF NOT EXISTS taxonomy_tags (
      id TEXT PRIMARY KEY,
      category TEXT NOT NULL,
      track TEXT NOT NULL DEFAULT '',
      subject TEXT NOT NULL DEFAULT '',
      name TEXT NOT NULL
    );
    CREATE TABLE IF NOT EXISTS question_tag_links (
      source_id TEXT NOT NULL REFERENCES question_catalog(source_id) ON DELETE CASCADE,
      tag_id TEXT NOT NULL REFERENCES taxonomy_tags(id) ON DELETE CASCADE,
      PRIMARY KEY (source_id, tag_id)
    );
    CREATE INDEX IF NOT EXISTS idx_qtags_tag ON question_tag_links(tag_id, source_id);

    CREATE VIRTUAL TABLE IF NOT EXISTS question_fts USING fts5(
      source_id UNINDEXED,
      stem,
      choices_text,
      passage_text,
      concept
    );
    ''')


def parse_difficulty_int(raw: Any) -> int | None:
    if raw is None or raw == '':
        return None
    if isinstance(raw, int):
        return raw if 1 <= raw <= 6 else None
    s = str(raw)
    m = re.search(r'([1-6])\s*/\s*6', s) or re.search(r'([1-6])\s*級', s)
    if m:
        return int(m.group(1))
    stars = s.count('★')
    if 1 <= stars <= 6:
        return stars
    m_d = re.search(r'\b([1-6])\b', s) or re.search(r'([1-6])', s)
    return int(m_d.group(1)) if m_d else None


def infer_interaction_kind(q: dict[str, Any]) -> str:
    explicit = q.get('interaction_kind')
    if explicit in ('single', 'multiple', 'fill', 'essay'):
        return explicit
    kind = q.get('kind', '')
    qtype = str(q.get('question_type') or '')
    if kind == 'single' or qtype == '單選題':
        return 'single'
    if kind == 'multiple' or qtype == '多選題':
        return 'multiple'
    if qtype in ('選填題', '填充題', '填答題'):
        return 'fill'
    text = str(q.get('stem') or q.get('body') or '')
    if re.search(r'_{2,}|（\s*填空\s*）|□|選填', text):
        return 'fill'
    return 'essay'


def infer_exam_coords(q: dict[str, Any]) -> tuple[int, int]:
    sem = int(q.get('semester') or 0)
    ex = int(q.get('exam') or q.get('exam_no') or 0)
    if sem or ex:
        return sem, ex
    if q.get('subject') in ('APCS', '機車筆試'):
        return (0, 0)
    m = re.search(r'(?<!\d)(?:11\d|12\d)([12])([123])(?=\D)', str(q.get('source') or ''))
    if m:
        return int(m.group(1)), int(m.group(2))
    return (0, 0)


def slugify_subject(subject: str) -> str:
    table = {
        '國語文': 'chinese',
        '國寫': 'chinese-writing',
        '國綜': 'chinese',
        '英語文': 'english',
        '英文': 'english',
        '數學 A': 'math-a',
        '數學A': 'math-a',
        '數學 B': 'math-b',
        '數學B': 'math-b',
        '物理': 'physics',
        '化學': 'chemistry',
        '地科': 'earth-science',
        '生物': 'biology',
        '歷史': 'history',
        '地理': 'geography',
        '公民': 'civics',
        '社會': 'social',
        '自然': 'natural',
        'APCS': 'apcs',
        '機車筆試': 'motorcycle',
    }
    return table.get(subject, re.sub(r'[^a-z0-9]+', '-', subject.lower()).strip('-') or 'other')


def derive_paper_meta(q: dict[str, Any]) -> dict[str, Any]:
    """Derive canonical `exam_papers` metadata for a legacy or structured question."""
    track = q.get('exam_track') or q.get('track')
    subject = str(q.get('subject') or '未分類')
    if not track:
        if subject == '機車筆試':
            track = 'motorcycle'
        elif str(q.get('source_id') or '').startswith('gsat-') or q.get('term') == '學科能力測驗':
            track = 'gsat'
        elif str(q.get('source_id') or '').startswith('apcs-20') and q.get('apcs_kind') == 'concept':
            track = 'apcs'
        else:
            track = 'term'

    year = int(q.get('year') or 0)
    sem, exam_no = infer_exam_coords(q)
    source = str(q.get('source') or '')
    sha = str(q.get('source_sha256') or '')

    if q.get('paper_id'):
        pid = str(q['paper_id'])
    elif track == 'motorcycle':
        pid = 'motorcycle-official-bank'
    elif track == 'gsat':
        raw_paper = str(q.get('source_paper') or f'{year}_{subject}')
        gsat_subj = raw_paper.split('_', 1)[1] if '_' in raw_paper else subject
        pid = f'gsat-{year}-{slugify_subject(gsat_subj)}'
    elif track == 'apcs':
        exam_tag = str(q.get('apcs_exam') or year or 'authored').lower()
        pid = f'apcs-concept-{exam_tag}'
    elif subject == 'APCS':
        pid = 'term-apcs-authored'
    else:
        variant_tag = ''
        if '自然組' in source:
            variant_tag = '-nat'
        elif '社會組' in source:
            variant_tag = '-soc'
        elif '高三' in source:
            variant_tag = '-g3'
        elif '高一' in source:
            variant_tag = '-g1'
        suffix = sha[:10] if sha else hashlib.sha256(source.encode()).hexdigest()[:10]
        if year and sem and exam_no:
            pid = f'term-{year}-{sem}-{exam_no}-{slugify_subject(subject)}{variant_tag}-{suffix}'
        else:
            pid = f'term-{slugify_subject(subject)}-{year or 0}-{suffix}'

    variant = str(q.get('variant') or '')
    if not variant and track == 'term':
        for v in ('自然組', '社會組', '高三', '高一', '高二'):
            if v in source:
                variant = v
                break

    if q.get('paper_title'):
        title = str(q['paper_title'])
    elif track == 'motorcycle':
        title = '機車筆試官方題庫'
    elif track == 'gsat':
        raw_paper = str(q.get('source_paper') or '')
        gsat_subj = raw_paper.split('_', 1)[1] if '_' in raw_paper else subject
        disp = GSAT_SUBJECT_TITLES.get(gsat_subj, gsat_subj)
        title = f'{year} 學年度學科能力測驗 · {disp}'
    elif track == 'apcs':
        apcs_exam = str(q.get('apcs_exam') or '')
        lang = str(q.get('language') or '')
        title = f'APCS 觀念題（程式識讀）· {apcs_exam}' + (f' ({lang})' if lang and lang not in apcs_exam else '')
    elif subject == 'APCS':
        title = 'APCS 原創觀念練習題庫'
    else:
        sem_str = '上學期' if sem == 1 else ('下學期' if sem == 2 else '')
        ex_str = f'第 {exam_no} 次段考' if exam_no else '歷屆練習'
        var_str = f'（{variant}）' if variant and variant != '高二' else ''
        yr_str = f'{year} 學年度' if year else ''
        title = f'{yr_str}{subject}{var_str} · {sem_str}{ex_str}'.strip(' ·')

    return {
        'id': pid,
        'track': track,
        'title': title,
        'subject': subject,
        'year': year,
        'semester': sem,
        'exam_no': exam_no,
        'variant': variant,
        'language': str(q.get('language') or ''),
        'visibility': str(q.get('visibility') or 'public'),
        'owner_user_id': str(q.get('owner_user_id') or ''),
        'source_filename': source,
        'source_sha256': sha,
    }


def section_rank(q: dict[str, Any]) -> int:
    """Rank sections in standard exam order when numbers reset across sections."""
    sec = str(q.get('section_title') or q.get('question_type') or '')
    ik = infer_interaction_kind(q)
    sid = str(q.get('source_id') or '')
    if '聽力' in sec or '聽力' in sid or '聽解' in sid:
        return 0
    if ik == 'single' or '單選' in sec or '單一選擇' in sid:
        return 1
    if ik == 'multiple' or '多選' in sec or '多重選擇' in sid:
        return 2
    if ik == 'fill' or '選填' in sec or '選填' in sid or '填充' in sec:
        return 3
    if '混合' in sec or '混合' in sid:
        return 4
    return 5


def parse_number_tuple(num_raw: Any) -> tuple[int, int, int, str]:
    """Parse question number like '1', '05', '18-2', 'A', '非選1-2', '作文' into sortable tuple."""
    s = unicodedata.normalize('NFKC', str(num_raw or '').strip())
    s = re.sub(r'^第\s*|\s*題$', '', s)
    if re.fullmatch(r'[A-Z]', s):
        return (2, ord(s) - 64, 0, s)
    m_num = re.match(r'^(\d+)(?:[-－._](\d+))?$', s)
    if m_num:
        return (1, int(m_num.group(1)), int(m_num.group(2) or 0), s)
    m_prefixed = re.search(r'(\d+)(?:[-－._](\d+))?', s)
    if m_prefixed:
        prefix_rank = 4 if ('非選' in s or '寫作' in s or '混合' in s) else 3
        return (prefix_rank, int(m_prefixed.group(1)), int(m_prefixed.group(2) or 0), s)
    cn_map = {'一': 1, '二': 2, '三': 3, '四': 4, '五': 5}
    for cn, val in cn_map.items():
        if cn in s:
            return (4, val, 0, s)
    if '作文' in s or '寫作' in s:
        return (5, 99, 0, s)
    return (6, 999, 0, s)


def canonical_slot_key(q: dict[str, Any], numbers_reset_across_sections: bool = True) -> str:
    if q.get('slot_key'):
        return str(q['slot_key'])
    kind_group, n1, n2, raw = parse_number_tuple(q.get('display_number') or q.get('number'))
    sec = section_rank(q) if numbers_reset_across_sections else 0
    if kind_group == 1:
        return f's{sec}-n{n1:03d}-{n2:02d}'
    if kind_group == 2:
        return f's3-alpha-{raw}'
    return f's{sec}-k{kind_group}-{n1:03d}-{n2:02d}-{raw}'


def candidate_priority(q: dict[str, Any], status: str, stable: bool) -> tuple[int, int, int, int, str]:
    """Higher tuple wins when deduplicating multiple imports of the same paper slot."""
    is_ready = 1 if (status == 'ready' and stable) else 0
    is_adapted = 1 if q.get('content_origin') == 'adapted' else 0
    is_verified = 1 if not quality_problem(q, True) else 0
    has_structured_opts = 1 if (q.get('option_a') and q.get('option_b')) else 0
    return (is_ready, is_adapted, is_verified, has_structured_opts, str(q.get('source_id') or ''))


def is_question_answerable(q: dict[str, Any]) -> tuple[bool, str]:
    """Deterministic readiness check matching and extending `app.is_stable`."""
    stem = str(q.get('stem') or q.get('body') or '').strip()
    if not stem:
        return False, 'empty_stem'
    is_moto = q.get('subject') == '機車筆試'
    if len(stem) < 5:
        return False, 'short_stem'
    if not is_moto and len(stem) < 11:
        if not (stem.endswith(('？', '?', '：', ':', '。')) or any(tag in stem for tag in ('如圖', '附圖', '如右圖', '如下圖'))):
            return False, 'truncated_stem'
    if PUA_CHAR_RE.search(stem):
        return False, 'garbled_pua_char'
    if PLACEHOLDER_PROMPT_RE.search(stem):
        return False, 'placeholder_prompt'
    if ANSWER_LEAK_RE.search(stem):
        return False, 'answer_leaked_in_stem'
    if '聽力' in str(q.get('source_id') or '') and not q.get('audio_materials'):
        return False, 'missing_audio'
    ik = infer_interaction_kind(q)
    if ik in ('single', 'multiple'):
        choices = q.get('choices')
        if not choices:
            if q.get('option_a') and q.get('option_b'):
                choices = [q.get(k) for k in ('option_a', 'option_b', 'option_c', 'option_d', 'option_e') if q.get(k)]
            else:
                choices = q.get('options') or []
        non_empty = [c for c in choices if (isinstance(c, dict) and str(c.get('text', '')).strip()) or (not isinstance(c, dict) and str(c).strip())]
        if len(non_empty) < 2:
            return False, 'insufficient_choices'
    if FIGURE_DEPENDENCY_RE.search(stem) and not q.get('images') and not q.get('inline_diagram'):
        return False, 'missing_figure'
    return True, ''


def infer_sub_subject_and_tags(q: dict[str, Any]) -> tuple[str, list[tuple[str, str, str]]]:
    """Return `(sub_subject, [(tag_id, category, tag_name), ...])`.

    For integrated GSAT papers (`自然`, `社會`), classifies sub-subjects
    (`物理`/`化學`/`生物`/`地科` or `歷史`/`地理`/`公民`) and curriculum units!
    """
    subj = str(q.get('subject') or '')
    text = unicodedata.normalize(
        'NFKC',
        str(q.get('passage_text') or '') + '\n' + re.split(r'[（(][A-EＡ-Ｅ][）)]', str(q.get('stem') or q.get('body') or ''))[0],
    )
    tags: list[tuple[str, str, str]] = []
    sub_subject = str(q.get('sub_subject') or '')

    if subj in ('自然', '社會'):
        target_subjects = ('物理', '化學', '地科') if subj == '自然' else ('歷史', '地理', '公民')
        scores: dict[str, int] = {s: 0 for s in target_subjects}
        for unit, pattern in CURRICULUM_COMPILED:
            if unit['subject'] in target_subjects and pattern.search(text):
                scores[unit['subject']] += 1
                tags.append((f"unit:{unit['id']}", 'unit', unit['name']))
        if subj == '自然':
            bio_hits = 0
            for bname, bpat in COMPILED_BIOLOGY:
                if bpat.search(text):
                    bio_hits += 1
                    slug = hashlib.sha256(bname.encode()).hexdigest()[:8]
                    tags.append((f'bio:{slug}', 'unit', bname))
            scores['生物'] = bio_hits
        best = max(scores.items(), key=lambda kv: kv[1])
        if best[1] > 0 and not sub_subject:
            sub_subject = best[0]
        if sub_subject:
            tags.append((f'sub:{slugify_subject(sub_subject)}', 'sub_subject', sub_subject))
    else:
        mapped_subj = {'國綜': '國語文', '英文': '英語文', '數學A': '數學 A', '數學B': '數學 B'}.get(subj, subj)
        for uid, _ in classify_curriculum({**q, 'subject': mapped_subj}):
            u_obj = next((u for u in CURRICULUM_UNITS if u['id'] == uid), None)
            if u_obj:
                tags.append((f'unit:{uid}', 'unit', u_obj['name']))

    if q.get('topic'):
        tname = str(q['topic']).strip()
        if tname:
            slug = hashlib.sha256(tname.encode()).hexdigest()[:8]
            tags.append((f'topic:{slug}', 'topic', tname))

    return sub_subject, tags


def validate_paper_package(pkg: dict[str, Any], rendered_dir: Path | None = None) -> list[str]:
    """Validate a Canonical Paper Package JSON before `upsert_paper_package`."""
    errors: list[str] = []
    paper = pkg.get('paper') or {}
    questions = pkg.get('questions') or []
    passages = {p['id']: p for p in (pkg.get('passages') or []) if isinstance(p, dict) and p.get('id')}

    for req in ('id', 'track', 'title', 'subject'):
        if not paper.get(req):
            errors.append(f'paper missing required field: {req}')
    if paper.get('track') not in ('term', 'gsat', 'apcs', 'motorcycle', 'cap'):
        errors.append(f"invalid paper.track: {paper.get('track')}")
    if not questions:
        errors.append('paper package contains 0 questions')

    rendered = Path(rendered_dir or os.environ.get('STUDY_RENDERED', ROOT / 'data/rendered')).resolve()
    seen_sids: set[str] = set()
    seen_slots: set[str] = set()

    for idx, q in enumerate(questions, 1):
        sid = str(q.get('source_id') or '')
        if not sid:
            errors.append(f'question #{idx} missing source_id')
            continue
        if sid in seen_sids:
            errors.append(f'duplicate source_id in package: {sid}')
        seen_sids.add(sid)

        slot = str(q.get('slot_key') or f'order-{idx:03d}')
        if slot in seen_slots:
            errors.append(f'duplicate slot_key in package: {slot} ({sid})')
        seen_slots.add(slot)

        stem = str(q.get('stem') or q.get('body') or '').strip()
        if not stem:
            errors.append(f'{sid}: empty stem')
        if PUA_CHAR_RE.search(stem):
            errors.append(f'{sid}: stem contains unnormalized PDF PUA character')
        if PLACEHOLDER_PROMPT_RE.search(stem):
            errors.append(f'{sid}: stem contains original-paper placeholder prompt')
        if ANSWER_LEAK_RE.search(stem):
            errors.append(f'{sid}: stem contains leaked answer/explanation marker')

        pid = q.get('passage_id')
        if pid and pid in passages and PUA_CHAR_RE.search(passages[pid].get('content_md', '')):
            errors.append(f'{sid}: passage {pid} contains unnormalized PDF PUA character')

        ik = infer_interaction_kind(q)
        choices = q.get('choices') or []
        if ik in ('single', 'multiple'):
            if len(choices) < 2:
                errors.append(f'{sid}: choice question has < 2 choices')
            vals = []
            for ch in choices:
                txt = str(ch.get('text') or '').strip()
                val = str(ch.get('value') or ch.get('label') or '').strip()
                if not txt or not val:
                    errors.append(f'{sid}: empty choice value or text')
                if PUA_CHAR_RE.search(txt):
                    errors.append(f'{sid}: choice {val} contains PUA character')
                vals.append(val)
            if q.get('grading', 'auto') == 'auto':
                corr = [str(x) for x in (q.get('correct') or [])]
                if not corr:
                    errors.append(f'{sid}: auto-graded choice question missing correct list')
                elif not set(corr).issubset(set(vals)):
                    errors.append(f'{sid}: correct {corr} not in choice values {vals}')
                elif ik == 'single' and len(corr) != 1:
                    errors.append(f'{sid}: single-choice question must have exactly 1 correct answer')

        for img in q.get('images') or []:
            if '原卷第' in img or 'page-' in img:
                errors.append(f'{sid}: full-page scan image is forbidden ({img})')
            img_path = (rendered / img).resolve()
            if not img_path.is_relative_to(rendered) or not img_path.is_file():
                errors.append(f'{sid}: missing rendered figure file {img}')

        if q.get('status', 'ready') == 'ready':
            ok, reason = is_question_answerable(q)
            if not ok:
                errors.append(f'{sid}: marked ready but failed answerability check ({reason})')

    return errors


def normalize_package_question(q: dict[str, Any], paper: dict[str, Any], passages: dict[str, dict[str, Any]], order: int) -> dict[str, Any]:
    """Normalize a Canonical Paper Package question into full `question_versions` JSON schema."""
    out = dict(q)
    ik = infer_interaction_kind(out)
    kind = 'single' if ik == 'single' else ('multiple' if ik == 'multiple' else 'written')
    out['kind'] = kind
    out['interaction_kind'] = ik
    out['exam_track'] = paper['track']
    out['paper_id'] = paper['id']
    out['paper_title'] = paper['title']
    out['paper_order'] = order
    out['subject'] = out.get('subject') or paper['subject']
    out['year'] = int(out.get('year') if out.get('year') is not None else paper.get('year', 0))
    out['semester'] = int(out.get('semester') if out.get('semester') is not None else paper.get('semester', 0))
    out['exam'] = int(out.get('exam') if out.get('exam') is not None else paper.get('exam_no', 0))
    out['number'] = str(out.get('display_number') or out.get('number') or order)
    out['display_number'] = out['number']
    out['section_title'] = str(out.get('section_title') or out.get('question_type') or '')
    out['visibility'] = out.get('visibility') or paper.get('visibility', 'public')
    out['owner_user_id'] = str(out.get('owner_user_id') or paper.get('owner_user_id', ''))
    out['language'] = str(out.get('language') or paper.get('language', ''))

    if out.get('passage_id') and out['passage_id'] in passages and not out.get('passage_text'):
        p_obj = passages[out['passage_id']]
        header = p_obj.get('header', '').strip()
        body_md = p_obj.get('content_md', '').strip()
        out['passage_text'] = f'{header}\n\n{body_md}'.strip() if header else body_md

    stem = str(out.get('stem') or out.get('body') or '').strip()
    out['stem'] = stem

    choices = out.get('choices') or []
    if ik in ('single', 'multiple') and choices:
        opt_labels = [str(ch['value']) for ch in choices]
        out['options'] = opt_labels
        for idx, letter in enumerate(('a', 'b', 'c', 'd', 'e')):
            out[f'option_{letter}'] = str(choices[idx]['text']).strip() if idx < len(choices) else None
        formatted_opts = '\n'.join(f"({ch['label']}) {ch['text']}" for ch in choices)
        prefix = (out['passage_text'] + '\n\n') if out.get('passage_text') else ''
        out['body'] = f'{prefix}{stem}\n{formatted_opts}'.strip()
    else:
        out.setdefault('options', [])
        prefix = (out['passage_text'] + '\n\n') if out.get('passage_text') else ''
        out['body'] = out.get('body') or f'{prefix}{stem}'.strip()

    out.setdefault('images', [])
    out.setdefault('concept', f"{out['subject']}歷屆試題")
    out.setdefault('grading', 'auto' if (ik in ('single', 'multiple') and out.get('correct')) else 'self')
    out.setdefault('content_origin', 'original')
    out.setdefault('status', 'ready')
    return out


def _index_single_question(
    conn,
    q: dict[str, Any],
    qid: str,
    status: str,
    paper_meta: dict[str, Any],
    paper_order: int,
    slot_key: str | None,
    catalog_seq: int,
    now: float,
    skip_fts_delete: bool = False,
    precomputed_units: dict[str, list[int]] | None = None,
) -> None:
    ok, block_reason = is_question_answerable(q)
    effective_quality = 'ready' if (status == 'ready' and ok) else 'disputed'
    if status != 'ready' and not block_reason:
        block_reason = str(q.get('issue') or 'pending_review')[:120]

    review_status = 'verified' if not quality_problem(q, True) else 'pending'
    ik = infer_interaction_kind(q)
    diff = parse_difficulty_int(q.get('difficulty'))
    if precomputed_units is not None and paper_meta['subject'] not in ('自然', '社會'):
        sub_subject = str(q.get('sub_subject') or '')
        tags = []
        for uid in precomputed_units.get(q['source_id'], ()):
            u_name = _UNIT_NAME_BY_ID.get(uid)
            if u_name:
                tags.append((f'unit:{uid}', 'unit', u_name))
        if q.get('topic'):
            tname = str(q['topic']).strip()
            if tname:
                tags.append((f'topic:{hashlib.sha256(tname.encode()).hexdigest()[:8]}', 'topic', tname))
    else:
        sub_subject, tags = infer_sub_subject_and_tags(q)

    passage_id = q.get('passage_id')
    if passage_id and q.get('passage_text'):
        conn.execute(
            '''INSERT INTO question_passages(id, paper_id, header, content_md, figures_json)
               VALUES(?, ?, ?, ?, '[]')
               ON CONFLICT(id) DO UPDATE SET content_md=excluded.content_md''',
            (passage_id, paper_meta['id'], '', str(q['passage_text'])),
        )
    else:
        passage_id = None

    conn.execute(
        '''INSERT INTO question_catalog(
             source_id, version_id, track, paper_id, paper_order, slot_key,
             section_title, display_number, subject, sub_subject, year, semester, exam_no,
             language, interaction_kind, question_type, grading, difficulty, concept,
             passage_id, has_figure, review_status, quality_status, block_reason,
             visibility, owner_user_id, catalog_seq, updated_at
           ) VALUES (?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?)
           ON CONFLICT(source_id) DO UPDATE SET
             version_id=excluded.version_id,
             track=excluded.track,
             paper_id=excluded.paper_id,
             paper_order=excluded.paper_order,
             slot_key=excluded.slot_key,
             section_title=excluded.section_title,
             display_number=excluded.display_number,
             subject=excluded.subject,
             sub_subject=excluded.sub_subject,
             year=excluded.year,
             semester=excluded.semester,
             exam_no=excluded.exam_no,
             language=excluded.language,
             interaction_kind=excluded.interaction_kind,
             question_type=excluded.question_type,
             grading=excluded.grading,
             difficulty=excluded.difficulty,
             concept=excluded.concept,
             passage_id=excluded.passage_id,
             has_figure=excluded.has_figure,
             review_status=excluded.review_status,
             quality_status=excluded.quality_status,
             block_reason=excluded.block_reason,
             visibility=excluded.visibility,
             owner_user_id=excluded.owner_user_id,
             catalog_seq=excluded.catalog_seq,
             updated_at=excluded.updated_at''',
        (
            q['source_id'],
            qid,
            paper_meta['track'],
            paper_meta['id'],
            paper_order,
            slot_key,
            str(q.get('section_title') or q.get('question_type') or ''),
            str(q.get('display_number') or q.get('number') or ''),
            paper_meta['subject'],
            sub_subject,
            paper_meta['year'],
            paper_meta['semester'],
            paper_meta['exam_no'],
            paper_meta['language'],
            ik,
            str(q.get('question_type') or q.get('kind') or ''),
            str(q.get('grading') or 'auto'),
            diff,
            str(q.get('concept') or ''),
            passage_id,
            1 if q.get('images') else 0,
            review_status,
            effective_quality,
            block_reason,
            paper_meta['visibility'],
            paper_meta['owner_user_id'],
            catalog_seq,
            now,
        ),
    )

    conn.execute('DELETE FROM question_tag_links WHERE source_id=?', (q['source_id'],))
    for tag_id, category, tag_name in tags:
        conn.execute(
            '''INSERT INTO taxonomy_tags(id, category, track, subject, name)
               VALUES(?,?,?,?,?)
               ON CONFLICT(id) DO UPDATE SET name=excluded.name''',
            (tag_id, category, paper_meta['track'], paper_meta['subject'], tag_name),
        )
        conn.execute(
            'INSERT OR IGNORE INTO question_tag_links(source_id, tag_id) VALUES(?,?)',
            (q['source_id'], tag_id),
        )

    choices_text = ' '.join(
        str(ch.get('text', '')) for ch in (q.get('choices') or []) if isinstance(ch, dict)
    ) or ' '.join(str(q.get(k) or '') for k in ('option_a', 'option_b', 'option_c', 'option_d', 'option_e'))
    if not skip_fts_delete:
        conn.execute('DELETE FROM question_fts WHERE source_id=?', (q['source_id'],))
    if effective_quality == 'ready':
        conn.execute(
            'INSERT INTO question_fts(source_id, stem, choices_text, passage_text, concept) VALUES(?,?,?,?,?)',
            (
                q['source_id'],
                str(q.get('stem') or q.get('body') or ''),
                choices_text,
                str(q.get('passage_text') or ''),
                str(q.get('concept') or ''),
            ),
        )


def refresh_paper_counts(conn, paper_ids: set[str] | None = None) -> None:
    if paper_ids:
        placeholders = ','.join('?' for _ in paper_ids)
        rows = conn.execute(
            f'''SELECT paper_id,
                       count(*) AS total_cnt,
                       sum(CASE WHEN quality_status='ready' THEN 1 ELSE 0 END) AS ready_cnt
                FROM question_catalog
                WHERE paper_id IN ({placeholders})
                GROUP BY paper_id''',
            tuple(paper_ids),
        ).fetchall()
        counts = {r[0]: (r[1], r[2] or 0) for r in rows}
        for pid in paper_ids:
            tot, rdy = counts.get(pid, (0, 0))
            conn.execute('UPDATE exam_papers SET question_count=?, ready_count=? WHERE id=?', (tot, rdy, pid))
    else:
        conn.execute(
            '''UPDATE exam_papers SET
                 question_count = COALESCE((SELECT count(*) FROM question_catalog qc WHERE qc.paper_id = exam_papers.id), 0),
                 ready_count = COALESCE((SELECT sum(CASE WHEN qc.quality_status='ready' THEN 1 ELSE 0 END) FROM question_catalog qc WHERE qc.paper_id = exam_papers.id), 0)'''
        )


def upsert_paper_package(conn, pkg: dict[str, Any], rendered_dir: Path | None = None, strict: bool = True, skip_schema_init: bool = False) -> dict[str, Any]:
    """Atomically insert or update a single exam paper without touching other papers or user records."""
    if not skip_schema_init:
        init_bank_schema(conn)
    if strict:
        errs = validate_paper_package(pkg, rendered_dir=rendered_dir)
        if errs:
            raise ValueError('Paper package validation failed:\n- ' + '\n- '.join(errs[:25]))

    now = time.time()
    paper = dict(pkg['paper'])
    pid = paper['id']
    passages = {p['id']: p for p in (pkg.get('passages') or []) if isinstance(p, dict) and p.get('id')}

    conn.execute(
        '''INSERT INTO exam_papers(
             id, track, title, subject, year, semester, exam_no, variant, language,
             visibility, owner_user_id, source_filename, source_sha256, updated_at
           ) VALUES (?,?,?,?,?,?,?,?,?,?,?,?,?,?)
           ON CONFLICT(id) DO UPDATE SET
             track=excluded.track,
             title=excluded.title,
             subject=excluded.subject,
             year=excluded.year,
             semester=excluded.semester,
             exam_no=excluded.exam_no,
             variant=excluded.variant,
             language=excluded.language,
             visibility=excluded.visibility,
             owner_user_id=excluded.owner_user_id,
             source_filename=excluded.source_filename,
             source_sha256=excluded.source_sha256,
             updated_at=excluded.updated_at''',
        (
            pid,
            paper['track'],
            paper['title'],
            paper['subject'],
            int(paper.get('year') or 0),
            int(paper.get('semester') or 0),
            int(paper.get('exam_no') or 0),
            str(paper.get('variant') or ''),
            str(paper.get('language') or ''),
            str(paper.get('visibility') or 'public'),
            str(paper.get('owner_user_id') or ''),
            str(paper.get('source_filename') or ''),
            str(paper.get('source_sha256') or ''),
            now,
        ),
    )

    for p_obj in passages.values():
        conn.execute(
            '''INSERT INTO question_passages(id, paper_id, header, content_md, figures_json)
               VALUES (?,?,?,?,?)
               ON CONFLICT(id) DO UPDATE SET
                 paper_id=excluded.paper_id,
                 header=excluded.header,
                 content_md=excluded.content_md,
                 figures_json=excluded.figures_json''',
            (
                p_obj['id'],
                pid,
                str(p_obj.get('header') or ''),
                str(p_obj['content_md']),
                json.dumps(p_obj.get('figures') or [], ensure_ascii=False),
            ),
        )

    # Clear old catalog & FTS entries for this paper in bulk ONLY if this paper already existed
    old_sids = [r[0] for r in conn.execute('SELECT source_id FROM question_catalog WHERE paper_id=?', (pid,)).fetchall()]
    new_sids = {str(q['source_id']) for q in pkg['questions']}
    if old_sids:
        all_paper_sids = set(old_sids) | new_sids
        ph = ','.join('?' for _ in all_paper_sids)
        conn.execute(f'DELETE FROM question_fts WHERE source_id IN ({ph})', tuple(all_paper_sids))
    removed_sids = set(old_sids) - new_sids
    for r_sid in removed_sids:
        conn.execute('UPDATE question_versions SET active=0 WHERE source_id=?', (r_sid,))
        conn.execute('UPDATE questions SET active=0 WHERE source_id=?', (r_sid,))
        conn.execute('DELETE FROM question_catalog WHERE source_id=?', (r_sid,))
    # Temporarily clear slot_key on existing rows of this paper to avoid transient slot collision on reorder
    conn.execute('UPDATE question_catalog SET slot_key=NULL WHERE paper_id=?', (pid,))

    max_seq = conn.execute('SELECT COALESCE(MAX(catalog_seq), 0) FROM question_catalog').fetchone()[0]
    paper_meta = {
        'id': pid,
        'track': paper['track'],
        'title': paper['title'],
        'subject': paper['subject'],
        'year': int(paper.get('year') or 0),
        'semester': int(paper.get('semester') or 0),
        'exam_no': int(paper.get('exam_no') or 0),
        'language': str(paper.get('language') or ''),
        'visibility': str(paper.get('visibility') or 'public'),
        'owner_user_id': str(paper.get('owner_user_id') or ''),
    }

    ready_inserted = 0
    for idx, raw_q in enumerate(pkg['questions'], 1):
        order = int(raw_q.get('paper_order') or idx)
        q = normalize_package_question(raw_q, paper, passages, order)
        status = q.get('status', 'ready')
        payload = json.dumps(q, ensure_ascii=False, sort_keys=True)
        version = hashlib.sha256(payload.encode()).hexdigest()[:16]
        qid = f"{q['source_id']}-{version}"

        conn.execute('UPDATE question_versions SET active=0 WHERE source_id=? AND id!=?', (q['source_id'], qid))
        conn.execute('UPDATE questions SET active=0 WHERE source_id=? AND id!=?', (q['source_id'], qid))
        conn.execute(
            'INSERT INTO question_versions VALUES(?,?,?,?,?,1) ON CONFLICT(id) DO UPDATE SET status=excluded.status, active=1',
            (qid, q['source_id'], version, status, payload),
        )
        conn.execute(
            '''INSERT INTO questions (
                 id, source_id, question_type, stem, option_a, option_b, option_c, option_d, option_e,
                 answer, explanation, difficulty, subject, year, term, number, unit, concept,
                 grading, status, images, source, version, active, created_at, updated_at
               ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, 1, ?, ?)
               ON CONFLICT(id) DO UPDATE SET
                 question_type=excluded.question_type, stem=excluded.stem,
                 option_a=excluded.option_a, option_b=excluded.option_b, option_c=excluded.option_c,
                 option_d=excluded.option_d, option_e=excluded.option_e,
                 answer=excluded.answer, explanation=excluded.explanation, difficulty=excluded.difficulty,
                 subject=excluded.subject, year=excluded.year, term=excluded.term, number=excluded.number,
                 unit=excluded.unit, concept=excluded.concept, grading=excluded.grading, status=excluded.status,
                 images=excluded.images, source=excluded.source, version=excluded.version, active=1, updated_at=excluded.updated_at''',
            (
                qid, q['source_id'], q.get('question_type', q['kind']), q['stem'],
                q.get('option_a'), q.get('option_b'), q.get('option_c'), q.get('option_d'), q.get('option_e'),
                str(q.get('answer') or ''), str(q.get('explanation') or ''), str(q.get('difficulty') or ''),
                q['subject'], int(q.get('year') or 0), str(q.get('term') or paper['title']), str(q['number']),
                str(q.get('unit') or ''), str(q.get('concept') or ''), str(q.get('grading') or 'auto'),
                status, json.dumps(q.get('images') or [], ensure_ascii=False),
                str(q.get('source') or paper.get('source_filename', '')), version, now, now,
            ),
        )

        slot = str(raw_q.get('slot_key') or f'slot-{order:03d}')
        _index_single_question(conn, q, qid, status, paper_meta, order, slot, max_seq + idx, now, skip_fts_delete=True)
        if status == 'ready' and is_question_answerable(q)[0]:
            ready_inserted += 1

    refresh_paper_counts(conn, {pid})
    return {'paper_id': pid, 'total': len(pkg['questions']), 'ready': ready_inserted}


def sync_catalog_index(conn, catalog_items: list[tuple[str, str, dict[str, Any]]]) -> None:
    """Rebuild normalized `exam_papers` / `question_catalog` / `question_fts` for `catalog.json` rows.

    Preserves any independently upserted `gsat` or `apcs` papers in `exam_papers` & `question_catalog`!
    `catalog_items` is a list of `(qid, status, q_dict)` in catalog order.
    """
    init_bank_schema(conn)
    now = time.time()

    # Remove only term/motorcycle rows that belong to catalog.json rebuilds in bulk
    has_existing = conn.execute("SELECT 1 FROM question_catalog WHERE track IN ('term', 'motorcycle') LIMIT 1").fetchone()
    if has_existing:
        conn.execute("DELETE FROM question_fts WHERE source_id IN (SELECT source_id FROM question_catalog WHERE track IN ('term', 'motorcycle'))")
        conn.execute("DELETE FROM question_tag_links WHERE source_id IN (SELECT source_id FROM question_catalog WHERE track IN ('term', 'motorcycle'))")
        conn.execute("DELETE FROM question_catalog WHERE track IN ('term', 'motorcycle')")
        conn.execute("DELETE FROM exam_papers WHERE track IN ('term', 'motorcycle')")

    # Reuse already-computed curriculum units from `question_units` (avoid running 170 regexes twice!)
    precomputed_units: dict[str, list[int]] = {}
    if conn.execute("SELECT 1 FROM sqlite_master WHERE type='table' AND name='question_units'").fetchone():
        for sid, uid in conn.execute('SELECT source_id, unit_id FROM question_units').fetchall():
            precomputed_units.setdefault(sid, []).append(uid)

    # Group by paper_id so we can compute exact original-paper ordering & slot deduplication
    by_paper: dict[str, list[tuple[int, str, str, dict[str, Any], dict[str, Any]]]] = {}
    for seq, (qid, status, q) in enumerate(catalog_items, 1):
        pmeta = derive_paper_meta(q)
        by_paper.setdefault(pmeta['id'], []).append((seq, qid, status, q, pmeta))

    for pid, entries in by_paper.items():
        pmeta = entries[0][4]
        conn.execute(
            '''INSERT INTO exam_papers(
                 id, track, title, subject, year, semester, exam_no, variant, language,
                 visibility, owner_user_id, source_filename, source_sha256, updated_at
               ) VALUES (?,?,?,?,?,?,?,?,?,?,?,?,?,?)
               ON CONFLICT(id) DO UPDATE SET
                 title=excluded.title, subject=excluded.subject, year=excluded.year,
                 semester=excluded.semester, exam_no=excluded.exam_no, variant=excluded.variant,
                 source_filename=excluded.source_filename, source_sha256=excluded.source_sha256,
                 updated_at=excluded.updated_at''',
            (
                pmeta['id'], pmeta['track'], pmeta['title'], pmeta['subject'],
                pmeta['year'], pmeta['semester'], pmeta['exam_no'], pmeta['variant'],
                pmeta['language'], pmeta['visibility'], pmeta['owner_user_id'],
                pmeta['source_filename'], pmeta['source_sha256'], now,
            ),
        )

        if pmeta['track'] == 'motorcycle' or pmeta['subject'] == 'APCS':
            # Flat banks: order sequentially, every question keeps its own slot
            for idx, (seq, qid, status, q, pm) in enumerate(entries, 1):
                _index_single_question(conn, q, qid, status, pm, idx, f"flat-{q['source_id']}", seq, now, skip_fts_delete=True, precomputed_units=precomputed_units)
            continue

        # Detect whether question numbers reset across sections (e.g. single 1..20 + multiple 1..10)
        raw_nums = [parse_number_tuple(e[3].get('number'))[1] for e in entries if parse_number_tuple(e[3].get('number'))[0] == 1]
        resets = len(raw_nums) > len(set(raw_nums)) + 3

        # Pick the primary winner per canonical slot so duplicate imports / retired originals don't collide
        slot_winners: dict[str, tuple[int, str, str, dict[str, Any], dict[str, Any]]] = {}
        for item in entries:
            seq, qid, status, q, pm = item
            slot = canonical_slot_key(q, numbers_reset_across_sections=resets)
            stable = is_question_answerable(q)[0]
            prev = slot_winners.get(slot)
            if prev is None or candidate_priority(q, status, stable) > candidate_priority(prev[3], prev[2], is_question_answerable(prev[3])[0]):
                slot_winners[slot] = item

        winner_sids = {w[3]['source_id']: slot for slot, w in slot_winners.items()}

        # Sort winners in true original exam order
        def exam_order_key(item: tuple[int, str, str, dict[str, Any], dict[str, Any]]):
            _, _, _, q, _ = item
            k_grp, n1, n2, raw = parse_number_tuple(q.get('number'))
            sec = section_rank(q) if (resets or k_grp != 1) else 1
            page = int(q.get('page') or 999)
            return (sec, k_grp, n1, n2, page, raw, q['source_id'])

        ordered_winners = sorted(slot_winners.values(), key=exam_order_key)
        order_map = {w[3]['source_id']: idx for idx, w in enumerate(ordered_winners, 1)}

        for seq, qid, status, q, pm in entries:
            sid = q['source_id']
            if sid in winner_sids:
                _index_single_question(conn, q, qid, status, pm, order_map[sid], winner_sids[sid], seq, now, skip_fts_delete=True, precomputed_units=precomputed_units)
            else:
                # Non-winner duplicate/retired original stays in DB for history but not as an active paper slot
                _index_single_question(conn, {**q, 'issue': 'duplicate_or_superseded_slot'}, qid, 'disputed', pm, 9999, None, seq, now, skip_fts_delete=True, precomputed_units=precomputed_units)

    refresh_paper_counts(conn)
