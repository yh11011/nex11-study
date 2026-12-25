"""Reusable PDF digitization utilities: PUA/Symbol math normalization, pure-figure
cropping (never full-page or full-question screenshots), and 2-column code extraction.
"""
from __future__ import annotations

import hashlib
import json
import re
import unicodedata
from pathlib import Path
from typing import Any

import fitz

# Standard Windows Symbol / Wingdings / MT-Extra PUA (0xF000..0xF0FF) mapping
SYMBOL_PUA_MAP: dict[int, str] = {
    0xF020: ' ',
    0xF021: '!',
    0xF022: '∀',
    0xF023: '#',
    0xF024: '∃',
    0xF025: '%',
    0xF026: '&',
    0xF027: '∋',
    0xF028: '(',
    0xF029: ')',
    0xF02A: '*',
    0xF02B: '+',
    0xF02C: ',',
    0xF02D: '−',
    0xF02E: '.',
    0xF02F: '/',
    **{0xF030 + d: str(d) for d in range(10)},
    0xF03A: ':',
    0xF03B: ';',
    0xF03C: '<',
    0xF03D: '=',
    0xF03E: '>',
    0xF03F: '?',
    0xF040: '≅',
    0xF041: 'A',
    0xF042: 'B',
    0xF043: 'X',
    0xF044: 'Δ',
    0xF045: 'E',
    0xF046: 'Φ',
    0xF047: 'Γ',
    0xF048: 'H',
    0xF049: 'I',
    0xF04A: 'ϑ',
    0xF04B: 'K',
    0xF04C: 'Λ',
    0xF04D: 'M',
    0xF04E: 'N',
    0xF04F: 'O',
    0xF050: 'Π',
    0xF051: 'Θ',
    0xF052: 'P',
    0xF053: 'Σ',
    0xF054: 'T',
    0xF055: 'Υ',
    0xF056: 'ς',
    0xF057: 'Ω',
    0xF058: 'Ξ',
    0xF059: 'Ψ',
    0xF05A: 'Z',
    0xF05B: '[',
    0xF05C: '∴',
    0xF05D: ']',
    0xF05E: '⊥',
    0xF05F: '_',
    0xF060: '‾',
    0xF061: 'α',
    0xF062: 'β',
    0xF063: 'γ',
    0xF064: 'δ',
    0xF065: 'ε',
    0xF066: 'φ',
    0xF067: 'γ',
    0xF068: 'η',
    0xF069: 'ι',
    0xF06A: 'φ',
    0xF06B: 'κ',
    0xF06C: 'λ',
    0xF06D: 'μ',
    0xF06E: 'ν',
    0xF06F: 'ο',
    0xF070: 'π',
    0xF071: 'θ',
    0xF072: 'ρ',
    0xF073: 'σ',
    0xF074: 'τ',
    0xF075: 'υ',
    0xF076: '→',
    0xF077: 'ω',
    0xF078: 'ξ',
    0xF079: 'ψ',
    0xF07A: 'ζ',
    0xF07B: '{',
    0xF07C: '|',
    0xF07D: '}',
    0xF07E: '∼',
    0xF086: '→',
    0xF0A1: 'ϒ',
    0xF0A2: '′',
    0xF0A3: '≤',
    0xF0A4: '⁄',
    0xF0A5: '∞',
    0xF0A6: 'ƒ',
    0xF0A7: '♣',
    0xF0A8: '♦',
    0xF0A9: '♥',
    0xF0AA: '♠',
    0xF0AB: '↔',
    0xF0AC: '←',
    0xF0AD: '↑',
    0xF0AE: '→',
    0xF0AF: '↓',
    0xF0B0: '°',
    0xF0B1: '±',
    0xF0B2: '″',
    0xF0B3: '≥',
    0xF0B4: '×',
    0xF0B5: '∝',
    0xF0B6: '∂',
    0xF0B7: '•',
    0xF0B8: '÷',
    0xF0B9: '≠',
    0xF0BA: '≡',
    0xF0BB: '≈',
    0xF0BC: '…',
    0xF0BD: '|',
    0xF0BE: '─',
    0xF0BF: '↵',
    0xF0C0: 'ℵ',
    0xF0C1: 'ℑ',
    0xF0C2: 'ℜ',
    0xF0C3: '℘',
    0xF0C4: '⊗',
    0xF0C5: '⊕',
    0xF0C6: '∅',
    0xF0C7: '∩',
    0xF0C8: '∪',
    0xF0C9: '⊃',
    0xF0CA: '⊇',
    0xF0CB: '⊄',
    0xF0CC: '⊂',
    0xF0CD: '⊆',
    0xF0CE: '∈',
    0xF0CF: '∉',
    0xF0D0: '∠',
    0xF0D1: '∇',
    0xF0D2: '®',
    0xF0D3: '©',
    0xF0D4: '™',
    0xF0D5: '∏',
    0xF0D6: '√',
    0xF0D7: '⋅',
    0xF0D8: '¬',
    0xF0D9: '∧',
    0xF0DA: '∨',
    0xF0DB: '⇔',
    0xF0DC: '⇐',
    0xF0DD: '⇑',
    0xF0DE: '⇒',
    0xF0DF: '⇓',
    0xF0E0: '→',
    0xF0E1: '⟨',
    0xF0E5: '∑',
    # Multi-piece brackets / parens / braces in SymbolMT -> clean single delimiters or blanks
    0xF0E6: '(',
    0xF0E7: '',
    0xF0E8: '(',
    0xF0E9: '[',
    0xF0EA: '',
    0xF0EB: '[',
    0xF0EC: '{',
    0xF0ED: '{',
    0xF0EE: '',
    0xF0EF: '',
    0xF0F1: '⟩',
    0xF0F2: '∫',
    0xF0F3: '∫',
    0xF0F4: '',
    0xF0F5: '',
    0xF0F6: ')',
    0xF0F7: '',
    0xF0F8: ')',
    0xF0F9: ']',
    0xF0FA: '',
    0xF0FB: ']',
    0xF0FC: '}',
    0xF0FD: '}',
    0xF0FE: '',
}

MT_EXTRA_OVERRIDES: dict[int, str] = {
    0xF04C: '…',
    0xF04D: '⋮',
    0xF04F: '⋱',
    0xF076: '→',
    0xF086: '→',
}

WINGDINGS_OVERRIDES: dict[int, str] = {
    0xF0E0: '→',
    0xF0E8: '→',
    0xF0FC: '✓',
    0xF06C: '●',
    0xF0A8: '□',
}


def normalize_pua_char(ch: str, font: str = '') -> str:
    code = ord(ch)
    if '\uf900' <= ch <= '\ufaff':
        return unicodedata.normalize('NFKC', ch)
    if not (0xE000 <= code <= 0xF8FF):
        return ch
    font_l = font.lower()
    if 'extra' in font_l and code in MT_EXTRA_OVERRIDES:
        return MT_EXTRA_OVERRIDES[code]
    if 'wingding' in font_l and code in WINGDINGS_OVERRIDES:
        return WINGDINGS_OVERRIDES[code]
    if code in SYMBOL_PUA_MAP:
        return SYMBOL_PUA_MAP[code]
    # Fallback for shifted ASCII in PUA
    low = code & 0xFF
    if 0x20 <= low <= 0x7E:
        return chr(low)
    return ''


def normalize_pua_text(text: str, font: str = '') -> str:
    if not text:
        return ''
    out = ''.join(normalize_pua_char(c, font) for c in text).replace('\x00', '')
    # Clean leftover PUA if any exotic codepoints remain
    out = re.sub(r'[\ue000-\uf8ff]', '', out)
    return out


def extract_clean_page_text(page: fitz.Page) -> str:
    """Extract readable text from a PDF page with font-aware Symbol/PUA normalization
    and inline reconstruction of split math lines (e.g. coordinates, fractions, inequalities).
    """
    lines_out: list[tuple[float, float, str]] = []
    for block in page.get_text('dict').get('blocks', []):
        if block.get('type') != 0:
            continue
        for line in block.get('lines', []):
            bbox = line['bbox']
            parts = []
            for span in line.get('spans', []):
                txt = normalize_pua_text(span.get('text', ''), span.get('font', ''))
                if txt:
                    parts.append(txt)
            joined = ''.join(parts)
            if joined.strip():
                lines_out.append((round(bbox[1], 1), round(bbox[0], 1), joined))

    # Group lines that share nearly identical y-coordinate (within 3.5pt) into horizontal lines
    lines_out.sort(key=lambda item: (item[0], item[1]))
    merged: list[str] = []
    cur_y: float | None = None
    cur_row: list[tuple[float, str]] = []
    for y, x, txt in lines_out:
        if cur_y is None or abs(y - cur_y) <= 3.5:
            if cur_y is None:
                cur_y = y
            cur_row.append((x, txt))
        else:
            cur_row.sort(key=lambda it: it[0])
            merged.append(' '.join(t.strip() for _, t in cur_row if t.strip()))
            cur_y = y
            cur_row = [(x, txt)]
    if cur_row:
        cur_row.sort(key=lambda it: it[0])
        merged.append(' '.join(t.strip() for _, t in cur_row if t.strip()))

    filtered = []
    for line in merged:
        s = line.strip()
        if not s:
            continue
        if re.fullmatch(r'(?:第\s*\d+\s*頁|共\s*\d+\s*頁|[-－─]\s*\d+\s*[-－─]|\d+\s*/\s*\d+|\d{3}年學測.*|請記得在答題卷.*)', s):
            continue
        filtered.append(s)
    text = '\n'.join(filtered)
    # Collapse common Equation-Editor line splits like "0\na >" or "( ,0) P a"
    text = re.sub(r'\(\s*,\s*([^)\n]+)\)\s*([A-Z])\s+([a-z0-9]+)', r'\2(\3, \1)', text)
    text = re.sub(r'[ \t]{2,}', ' ', text)
    return text


def extract_pure_figures_in_band(
    doc: fitz.Document,
    page_idx: int,
    y0: float,
    y1: float,
    source_sha256: str,
    rendered_dir: Path,
    prefix: str = 'figure-',
    x_min: float = 0.0,
) -> tuple[list[str], list[dict[str, Any]]]:
    """Crop ONLY pure diagram/chart/figure regions inside vertical band `[y0, y1]` on `page_idx`.

    Never crops full pages or full question stems/options!
    Detects embedded raster illustrations and clustered vector diagrams.
    """
    page = doc[page_idx]
    pw, ph = page.rect.width, page.rect.height
    band = fitz.Rect(x_min, max(35.0, y0 - 6.0), pw - 15.0, min(ph - 30.0, y1 + 6.0))
    if band.is_empty or band.height < 16:
        return [], []

    candidate_rects: list[fitz.Rect] = []

    # 1. Embedded raster illustrations (excluding tiny header icons or full-page scans)
    for im in page.get_images():
        xref = im[0]
        for r in page.get_image_rects(xref):
            if r.width < 32 or r.height < 22:
                continue
            if r.width > pw * 0.92 and r.height > ph * 0.80:
                continue
            if r.y1 < 68 and r.height < 45:
                continue  # header logo
            inter = r & band
            if not inter.is_empty and inter.height >= min(20.0, r.height * 0.55):
                padded = fitz.Rect(
                    max(12.0, r.x0 - 6.0),
                    max(35.0, r.y0 - 6.0),
                    min(pw - 12.0, r.x1 + 6.0),
                    min(ph - 25.0, r.y1 + 6.0),
                )
                candidate_rects.append(padded)

    # 2. Vector drawing clusters (geometric figures, circuits, coordinate plots, maps)
    if not candidate_rects:
        draw_rects: list[fitz.Rect] = []
        for d in page.get_drawings():
            r = d.get('rect')
            if not r or r.is_empty:
                continue
            # Skip full-width horizontal rules / page frames
            if r.width > pw * 0.82 and r.height < 6:
                continue
            if r.width > pw * 0.88 and r.height > ph * 0.80:
                continue
            if r.y1 < 68:
                continue
            if not (r & band).is_empty:
                draw_rects.append(fitz.Rect(r))
        if len(draw_rects) >= 4:
            union = draw_rects[0]
            for dr in draw_rects[1:]:
                union |= dr
            if union.width >= 36 and union.height >= 28 and not (union.width > pw * 0.9 and union.height > ph * 0.8):
                padded = fitz.Rect(
                    max(12.0, union.x0 - 10.0),
                    max(35.0, union.y0 - 10.0),
                    min(pw - 12.0, union.x1 + 10.0),
                    min(ph - 25.0, union.y1 + 10.0),
                )
                candidate_rects.append(padded)

    # Merge overlapping figure rects so multi-part figures render cleanly without duplication
    merged_rects: list[fitz.Rect] = []
    for r in sorted(candidate_rects, key=lambda rect: (round(rect.y0, 1), round(rect.x0, 1))):
        expanded = fitz.Rect(r.x0 - 8, r.y0 - 8, r.x1 + 8, r.y1 + 8)
        placed = False
        for idx, existing in enumerate(merged_rects):
            if not (existing & expanded).is_empty:
                merged_rects[idx] = existing | r
                placed = True
                break
        if not placed:
            merged_rects.append(r)

    rendered_dir.mkdir(parents=True, exist_ok=True)
    images: list[str] = []
    proofs: list[dict[str, Any]] = []
    for r in merged_rects:
        region = [page_idx + 1, round(r.x0, 1), round(r.y0, 1), round(r.x1, 1), round(r.y1, 1)]
        identity = json.dumps([source_sha256, region], sort_keys=True)
        fname = f'{prefix}{hashlib.sha256(identity.encode()).hexdigest()[:24]}.png'
        out_path = rendered_dir / fname
        if not out_path.exists():
            pix = page.get_pixmap(matrix=fitz.Matrix(2.0, 2.0), clip=r, alpha=False)
            pix.save(out_path)
        sha = hashlib.sha256(out_path.read_bytes()).hexdigest()
        images.append(fname)
        proofs.append({
            'file': fname,
            'sha256': sha,
            'source_sha256': source_sha256,
            'regions': [region],
            'verification': 'source_crop',
        })
    return images, proofs


def _is_code_line(text: str, font: str, x0: float, right_col_threshold: float = 255.0) -> bool:
    if x0 >= right_col_threshold:
        return True
    font_l = font.lower()
    if any(k in font_l for k in ('consolas', 'courier', 'mono', 'lucida')):
        return True
    s = text.strip()
    if re.match(r'^(?:int|void|char|float|double|bool|long|def|for|while|if|elif|else|switch|case|return|print|printf|#include)\b', s):
        return True
    if re.match(r'^[{}()\[\];]+$', s) or ('=' in s and s.endswith(';')):
        return True
    return False


def parse_apcs_concept_pdf(pdf_path: Path, exam_name: str, lang: str) -> list[dict[str, Any]]:
    """Digitize an APCS concept PDF into clean stem + fenced IDE code + full A..D choices.

    Removes all red answer highlights and attaches ZERO original-paper crop images!
    """
    doc = fitz.open(pdf_path)
    starts: list[tuple[int, float, int]] = []
    answers: list[tuple[int, float, str]] = []

    for pi, page in enumerate(doc):
        for block in page.get_text('dict').get('blocks', []):
            for line in block.get('lines', []):
                text = ''.join(s['text'] for s in line.get('spans', [])).strip()
                x, y = line['bbox'][:2]
                m_q = re.match(r'^(\d{1,2})\.', text)
                if x < 110 and m_q:
                    starts.append((pi, y, int(m_q.group(1))))
                red = ''.join(
                    s['text']
                    for s in line.get('spans', [])
                    if ((s['color'] >> 16) & 255) > 150 and ((s['color'] >> 8) & 255) < 80
                )
                m_a = re.search(r'\(([A-D])\)', red)
                if m_a:
                    answers.append((pi, y, m_a.group(1)))

    starts.sort()
    expected = 30 if '識讀' in pdf_path.name else 25
    if [s[2] for s in starts] != list(range(1, expected + 1)):
        raise ValueError(f'Incomplete APCS numbering in {pdf_path.name}: {[s[2] for s in starts]}')

    fence_lang = 'python' if lang.lower().startswith('python') else 'c'
    results: list[dict[str, Any]] = []

    for idx, (pi, y_start, qnum) in enumerate(starts):
        end_pos = starts[idx + 1][:2] if idx + 1 < len(starts) else (len(doc), 9999.0)
        ans_cands = [a for a in answers if (pi, y_start - 2) <= a[:2] < end_pos]
        if len(ans_cands) != 1:
            raise ValueError(f'Answer ambiguity in {pdf_path.name} #{qnum}: {ans_cands}')
        correct_letter = ans_cands[0][2]

        last_page = end_pos[0] if (end_pos[0] < len(doc) and end_pos[1] > 95) else max(pi, end_pos[0] - 1)
        left_lines: list[str] = []
        right_code_raw: list[tuple[int, float, float, str]] = []

        for pno in range(pi, last_page + 1):
            y_min = max(55.0, y_start - 6.0) if pno == pi else 55.0
            y_max = (end_pos[1] - 4.0) if (idx + 1 < len(starts) and end_pos[0] == pno) else (doc[pno].rect.height - 32.0)
            if 'C題本' in pdf_path.name and qnum == 21 and pno == last_page and pno != pi:
                y_max = 272.0
            if 'C題本' in pdf_path.name and qnum == 22 and pno == pi:
                y_min = 262.0

            left_blocks_lines: list[tuple[int, float, float, str, str]] = []
            for bi, block in enumerate(doc[pno].get_text('dict').get('blocks', [])):
                if block.get('type') != 0:
                    continue
                b_lines: list[tuple[float, float, str, str]] = []
                for line in block.get('lines', []):
                    lx0, ly0, lx1, ly1 = line['bbox']
                    y_mid = (ly0 + ly1) / 2.0
                    if not (y_min <= y_mid <= y_max):
                        continue
                    raw_txt = ''.join(normalize_pua_text(s['text'], s.get('font', '')) for s in line.get('spans', []))
                    if not raw_txt.strip():
                        continue
                    s_clean = raw_txt.strip()
                    is_margin = (ly0 < 70.0 or ly0 > doc[pno].rect.height - 85.0)
                    if is_margin and re.fullmatch(r'(?:\d{1,2}|大學程式設計先修檢測.*|程式設計觀念題|\d+\s*年\s*\d+\s*月\s*\d+\s*日)', s_clean):
                        continue
                    if re.fullmatch(r'(?:大學程式設計先修檢測.*|程式設計觀念題|\d+\s*年\s*\d+\s*月\s*\d+\s*日)', s_clean):
                        continue
                    dom_font = line['spans'][0].get('font', '') if line.get('spans') else ''
                    b_lines.append((round(ly0, 1), round(lx0, 1), raw_txt.rstrip('\r\n'), dom_font))
                if not b_lines:
                    continue

                min_bx = min(it[1] for it in b_lines)
                has_opt_marker = any(re.match(r'^\s*[（(][A-D][）)]', it[2]) for it in b_lines)
                block_is_mono = all(
                    any(k in it[3].lower() for k in ('consolas', 'courier', 'mono', 'lucida'))
                    or it[2].strip().startswith(('//', '#', '…', '...', '{', '}'))
                    for it in b_lines
                )
                is_right_code_block = (
                    (min_bx >= 228.0 and not (has_opt_marker and min_bx < 310.0))
                    or (min_bx >= 165.0 and not has_opt_marker and block_is_mono)
                )
                if is_right_code_block:
                    for ly, lx, rtxt, _ in b_lines:
                        right_code_raw.append((pno, ly, lx, rtxt))
                else:
                    # Group horizontal cells within the same block (e.g. multi-column table rows)
                    b_lines.sort(key=lambda it: (it[0], it[1]))
                    row_y: float | None = None
                    row_cells: list[tuple[float, str, str]] = []
                    for ly, lx, rtxt, df in b_lines:
                        if row_y is not None and abs(ly - row_y) <= 2.8:
                            row_cells.append((lx, rtxt.strip(), df))
                        else:
                            if row_cells:
                                row_cells.sort(key=lambda c: c[0])
                                joined = ' | '.join(c[1] for c in row_cells) if len(row_cells) >= 3 else row_cells[0][1]
                                if len(row_cells) == 2:
                                    joined = f'{row_cells[0][1]} {row_cells[1][1]}'
                                left_blocks_lines.append((bi, row_y or ly, row_cells[0][0], joined, row_cells[0][2]))
                            row_y = ly
                            row_cells = [(lx, rtxt.rstrip(), df)]
                    if row_cells:
                        row_cells.sort(key=lambda c: c[0])
                        joined = ' | '.join(c[1].strip() for c in row_cells) if len(row_cells) >= 3 else row_cells[0][1]
                        if len(row_cells) == 2:
                            joined = f'{row_cells[0][1].strip()} {row_cells[1][1].strip()}'
                        left_blocks_lines.append((bi, row_y or 0.0, row_cells[0][0], joined, row_cells[0][2]))

            # Sort left blocks primarily by vertical start of each block, keeping side-by-side blocks intact
            block_min_y: dict[int, tuple[float, float]] = {}
            for bi, ly, lx, _, _ in left_blocks_lines:
                if bi not in block_min_y:
                    block_min_y[bi] = (ly, lx)
            left_blocks_lines.sort(key=lambda it: (round(block_min_y[it[0]][0] / 18.0), block_min_y[it[0]][1], it[0], it[1]))

            # Format consecutive 3+ cell pipe rows as proper GFM Markdown table,
            # and wrap consecutive monospace code blocks in the left column (e.g. f1 alongside f2)
            idx_l = 0
            while idx_l < len(left_blocks_lines):
                line_s = left_blocks_lines[idx_l][3]
                line_font = left_blocks_lines[idx_l][4]
                if line_s.count(' | ') >= 2:
                    tbl_rows = []
                    while idx_l < len(left_blocks_lines) and left_blocks_lines[idx_l][3].count(' | ') >= 2:
                        tbl_rows.append(left_blocks_lines[idx_l][3].strip())
                        idx_l += 1
                    if len(tbl_rows) >= 2:
                        ncols = tbl_rows[0].count(' | ') + 1
                        sep = ' | '.join(['---'] * ncols)
                        left_lines.append('')
                        left_lines.append(f'| {tbl_rows[0]} |')
                        left_lines.append(f'| {sep} |')
                        for tr in tbl_rows[1:]:
                            left_lines.append(f'| {tr} |')
                        left_lines.append('')
                        continue
                is_left_mono_code = (
                    any(k in line_font.lower() for k in ('consolas', 'courier', 'mono', 'lucida'))
                    and not re.match(r'^\s*[（(][A-D][）)]', line_s)
                    and not re.match(r'^\s*\d{1,2}\.', line_s)
                )
                if is_left_mono_code:
                    mono_group: list[tuple[float, str]] = []
                    while idx_l < len(left_blocks_lines):
                        _, _, lx_m, ls_m, lf_m = left_blocks_lines[idx_l]
                        if (
                            any(k in lf_m.lower() for k in ('consolas', 'courier', 'mono', 'lucida'))
                            and not re.match(r'^\s*[（(][A-D][）)]', ls_m)
                            and not re.match(r'^\s*\d{1,2}\.', ls_m)
                        ):
                            mono_group.append((lx_m, ls_m.rstrip()))
                            idx_l += 1
                        else:
                            break
                    if len(mono_group) >= 3:
                        base_lx = min(x for x, t in mono_group if t.strip())
                        code_ls = []
                        for x, t in mono_group:
                            lead = len(t) - len(t.lstrip(' '))
                            x_ind = max(0, round((x - base_lx) / 16.0)) * 4
                            tot = lead + x_ind
                            if fence_lang == 'python' and tot > 0:
                                tot = max(4, round(tot / 4.0) * 4)
                            code_ls.append((' ' * tot) + t.lstrip(' '))
                        left_lines.append('')
                        left_lines.append(f'```{fence_lang}')
                        left_lines.extend(code_ls)
                        left_lines.append('```')
                        left_lines.append('')
                        continue
                    for _, ls_m in mono_group:
                        left_lines.append(ls_m.strip())
                    continue
                left_lines.append(line_s.strip())
                idx_l += 1

        # Reconstruct right-column code preserving BOTH leading spaces AND x-offset indentation!
        code_block_md = ''
        if right_code_raw:
            right_code_raw.sort(key=lambda it: (it[0], round(it[1], 1), it[2]))
            grouped_code: list[tuple[float, str]] = []
            cur_key: tuple[int, float] | None = None
            cur_segs: list[tuple[float, str]] = []
            for pno, ly, lx, rtxt in right_code_raw:
                if cur_key is not None and cur_key[0] == pno and abs(ly - cur_key[1]) <= 3.2:
                    cur_segs.append((lx, rtxt))
                else:
                    if cur_segs:
                        cur_segs.sort(key=lambda s: s[0])
                        first_seg = cur_segs[0][1].rstrip()
                        rest_segs = ' '.join(s[1].strip() for s in cur_segs[1:] if s[1].strip())
                        combined = f'{first_seg} {rest_segs}'.rstrip() if rest_segs else first_seg
                        grouped_code.append((cur_segs[0][0], combined))
                    cur_key = (pno, ly)
                    cur_segs = [(lx, rtxt)]
            if cur_segs:
                cur_segs.sort(key=lambda s: s[0])
                first_seg = cur_segs[0][1].rstrip()
                rest_segs = ' '.join(s[1].strip() for s in cur_segs[1:] if s[1].strip())
                combined = f'{first_seg} {rest_segs}'.rstrip() if rest_segs else first_seg
                grouped_code.append((cur_segs[0][0], combined))

            base_x = min(x for x, t in grouped_code if t.strip())
            formatted_code_lines: list[str] = []
            for x, txt in grouped_code:
                leading_spaces = len(txt) - len(txt.lstrip(' '))
                x_indent = max(0, round((x - base_x) / 16.0)) * 4
                total_spaces = leading_spaces + x_indent
                # Normalize slightly off-by-1 indents in Python PDFs (e.g. 3/7/11 spaces -> 4/8/12)
                if fence_lang == 'python' and total_spaces > 0:
                    total_spaces = max(4, round(total_spaces / 4.0) * 4)
                formatted_code_lines.append((' ' * total_spaces) + txt.lstrip(' '))
            code_str = '\n'.join(formatted_code_lines).strip('\n')
            if fence_lang == 'python' and code_str.strip():
                fixed_py: list[str] = []
                for ln in code_str.splitlines():
                    if fixed_py and fixed_py[-1].rstrip().endswith(':'):
                        prev_ind = len(fixed_py[-1]) - len(fixed_py[-1].lstrip(' '))
                        cur_ind = len(ln) - len(ln.lstrip(' '))
                        if ln.strip() and cur_ind <= prev_ind and not ln.lstrip().startswith(('def ', 'class ')):
                            ln = (' ' * (prev_ind + 4)) + ln.lstrip(' ')
                    fixed_py.append(ln)
                code_str = '\n'.join(fixed_py)
            if code_str.strip():
                code_block_md = f'```{fence_lang}\n{code_str}\n```'

        # Split left_lines into stem + options (A)..(D)
        left_text = '\n'.join(left_lines).strip()
        left_text = re.sub(rf'^\s*{qnum}\s*[.．、]\s*', '', left_text)
        # Replace "右側..." / "右列..." with natural phrasing since code is rendered cleanly below/inline
        left_text = re.sub(r'右側(?=\s*[A-Za-z_]|函|程|主程式|為|是|switch|\n)', '下方', left_text)
        left_text = re.sub(r'右列(?=的?程式)', '下方', left_text)

        # Special structured table + ASCII linked-list diagram for 105-03 #6 ("它所代表的串列如下圖")
        inline_diag = False
        if '它所代表的串列如下圖' in left_text:
            left_text = re.sub(
                r'1\s*\|\s*2\s*\|\s*3[\s\S]*?它所代表的串列如下圖(?:\s*\n\s*[a-c]){0,3}',
                (
                    "\n| 索引 | 1 | 2 | 3 |\n"
                    "| --- | --- | --- | --- |\n"
                    "| data | `'a'` | `'b'` | `'c'` |\n"
                    "| next | 2 | -1 | 1 |\n\n"
                    "它所代表的串列結構如下：\n"
                    "```text\n"
                    "[3] c (next=1) ──▶ [1] a (next=2) ──▶ [2] b (next=-1)\n"
                    "```"
                ),
                left_text,
            )
            left_text = re.sub(
                r'(呼叫完\s*RemoveNextElement\s*後，串列應為)\s*\n\s*c\s*\n\s*b',
                r"\1\n```text\n[3] c ──▶ [2] b\n```",
                left_text,
            )
            inline_diag = True

        opt_matches = list(re.finditer(r'(?:^|\n|\s)[（(]\s*([A-D])\s*[）)]\s*', left_text))
        # Find the final consecutive A, B, C, D group
        abcd_group: list[re.Match[str]] = []
        for i in range(len(opt_matches)):
            if opt_matches[i].group(1) == 'A':
                seq = [opt_matches[i]]
                expected_ord = ord('B')
                for j in range(i + 1, len(opt_matches)):
                    if ord(opt_matches[j].group(1)) == expected_ord:
                        seq.append(opt_matches[j])
                        expected_ord += 1
                        if expected_ord > ord('D'):
                            break
                if len(seq) == 4:
                    abcd_group = seq

        choices: list[dict[str, str]] = []
        if len(abcd_group) == 4:
            stem_part = left_text[:abcd_group[0].start()].strip()
            for idx_m, m in enumerate(abcd_group):
                end_m = abcd_group[idx_m + 1].start() if idx_m + 1 < 4 else len(left_text)
                opt_val = left_text[m.end():end_m].strip()
                # Collapse accidental single-line wraps inside short prose options, preserve multi-line code options
                if '\n' in opt_val and not re.search(r'[;{}()=]|if\b|for\b|while\b|def\b|print', opt_val):
                    opt_val = ' '.join(part.strip() for part in opt_val.splitlines() if part.strip())
                choices.append({'label': m.group(1), 'value': m.group(1), 'text': opt_val or m.group(1)})
        else:
            stem_part = left_text
            choices = [{'label': ch, 'value': ch, 'text': f'選項 {ch}'} for ch in 'ABCD']

        # Detect inline C/Python code inside stem_part when there was no separate right column
        if not code_block_md:
            stem_lines = stem_part.splitlines()
            prose_part: list[str] = []
            inline_code: list[str] = []
            in_code = False
            for sl in stem_lines:
                if _is_code_line(sl, '', 0.0, right_col_threshold=9999.0):
                    in_code = True
                    inline_code.append(sl)
                elif in_code and (sl.strip().startswith(('}', 'else', 'return', 'printf', 'print')) or re.search(r'[;{}]', sl)):
                    inline_code.append(sl)
                else:
                    if in_code and inline_code:
                        prose_part.append(f'```{fence_lang}\n' + '\n'.join(inline_code) + '\n```')
                        inline_code = []
                    in_code = False
                    prose_part.append(sl)
            if inline_code:
                prose_part.append(f'```{fence_lang}\n' + '\n'.join(inline_code) + '\n```')
            full_stem = '\n'.join(prose_part).strip()
        else:
            full_stem = f'{stem_part}\n\n{code_block_md}'.strip()

        full_stem = _protect_apcs_stem_markdown(full_stem)

        results.append({
            'number': qnum,
            'stem': full_stem,
            'choices': choices,
            'correct': correct_letter,
            'inline_diagram': inline_diag,
        })

    doc.close()
    return results


def _protect_apcs_stem_markdown(stem: str) -> str:
    """Protect star patterns, <placeholder> tags, and underscored identifiers in prose
    from being eaten or corrupted by Markdown / skipHtml rendering.
    """
    fence_re = re.compile(r'(```[\s\S]*?```)')
    parts = fence_re.split(stem)
    out_parts: list[str] = []
    for idx, part in enumerate(parts):
        if idx % 2 == 1:
            out_parts.append(part)
            continue
        leading_nl = '\n' if part.startswith('\n') else ''
        trailing_nl = '\n' if part.endswith('\n') else ''
        # 1. Wrap consecutive star-pattern lines (2+ lines of only '*' and spaces) in ```text
        lines = part.splitlines()
        new_lines: list[str] = []
        i = 0
        while i < len(lines):
            if re.fullmatch(r'\s*\*[\s\*]*', lines[i]):
                j = i
                while j < len(lines) and re.fullmatch(r'\s*\*[\s\*]*', lines[j]):
                    j += 1
                if j - i >= 2:
                    new_lines.append('```text')
                    new_lines.extend(lines[i:j])
                    new_lines.append('```')
                    i = j
                    continue
            new_lines.append(lines[i])
            i += 1
        seg = '\n'.join(new_lines)
        # 2. Wrap <placeholder> tags (e.g. <condition>) in backticks so skipHtml never drops them
        seg = re.sub(r'(?<!`)(<[A-Za-z_][A-Za-z0-9_ -]{0,30}>)(?!`)', r'`\1`', seg)
        # 3. Wrap underscored identifiers (e.g. a_ptr, a_ptrptr, r_value) in backticks
        seg = re.sub(r'(?<!`)\b([A-Za-z][A-Za-z0-9]*_[A-Za-z0-9_]+)\b(?!`)', r'`\1`', seg)
        if leading_nl and not seg.startswith('\n'):
            seg = leading_nl + seg
        if trailing_nl and not seg.endswith('\n'):
            seg = seg + trailing_nl
        out_parts.append(seg)
    return ''.join(out_parts)
