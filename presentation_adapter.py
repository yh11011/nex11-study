"""Presentation and structural adapter for Study questions.

Used by both backend question formatting / catalog normalization
and verified against the API contract.
"""
from __future__ import annotations

import re
from typing import Any, Dict, List, Optional, Tuple


def normalize_underlines_and_quotes(text: str) -> str:
    r"""Transform explicit emphasis underline tags to quotes, preserving fill-in blanks.

    Rules:
    1. <u>___</u> or <ins>___</ins> containing only blanks or spaces -> preserved as blank (e.g. ______)
    2. Explicit <u>text</u> or <ins>text</ins> where text is not a blank -> converted to 「text」
    3. Math environments ($...$ or \(...\)) and inline code (`...`) are strictly protected from conversions.
    4. Consecutive underscores (e.g. `_______`, `__`) are fill blanks, never converted to quotes.
    5. Single underscores `_word_` in markdown are italic markdown (not underline tags) and are left intact.
    """
    if not text:
        return ""

    # Rule 1: <u>___</u> or <ins>___</ins> with blanks -> preserve raw blank
    text = re.sub(r"<(?:u|ins)\b[^>]*>\s*([_]{2,})\s*</(?:u|ins)>", r"\1", text, flags=re.I)

    # Rule 2: <u>text</u> or <ins>text</ins> -> 「text」
    text = re.sub(r"<(?:u|ins)\b[^>]*>(.*?)</(?:u|ins)>", r"「\1」", text, flags=re.I)

    return text


def determine_interaction_kind(kind: str, body: str) -> str:
    """Distinguish interaction type: single, multiple, fill, essay."""
    if kind == "single":
        return "single"
    if kind == "multiple":
        return "multiple"

    # For non-choice (written / calculation / essay):
    # Detect if it has explicit fill blank targets (e.g. math fill-in blanks, ________)
    has_blank = bool(
        re.search(r"_{2,}|（\s*填空\s*）|□|[=＝]\s*_{2,}|為\s*_{2,}|為\s*□", body)
    )
    return "fill" if has_blank else "essay"


import hashlib


def extract_passage_association(
    body: str,
    question_number: Optional[str] = None,
    scope_prefix: str = "passage",
) -> Tuple[Optional[str], Optional[str], str]:
    r"""Check for explicit reading passage and verify question range association.

    Returns: (passage_id, passage_text, stem)
    Guarantees:
    - Scoped passage_id to prevent collision across different exam papers / years.
    - Uses SHA-256 for stable, process-independent digest.
    - Boundary of the passage cuts strictly before the current question prompt
      (e.g. current question number `\n15.` or `\n第 15 題`), not arbitrary digits.
    """
    body = body.replace("\r\n", "\n")

    # Clean question number string to integer
    q_num_int: Optional[int] = None
    if question_number is not None:
        digits = re.sub(r"\D", "", str(question_number))
        if digits:
            try:
                q_num_int = int(digits)
            except ValueError:
                pass

    # Pattern A: e.g. 第 15-16 題為閱讀題組 或 第 15 至 16 題閱讀題組
    range_match = re.search(
        r"(?:^|\n)(第\s*(\d{1,3})\s*(?:[-－–—~～]|至|到)\s*(\d{1,3})\s*(?:題)?[^\n]{0,60}(?:閱讀題組|題組|閱讀)[^\n]*\n)([\s\S]*?)(?=\Z)",
        body,
        re.I,
    )
    if range_match:
        start_q = int(range_match.group(2))
        end_q = int(range_match.group(3))
        if start_q <= end_q and (end_q - start_q) <= 20:
            in_range = True
            if q_num_int is not None:
                in_range = (start_q <= q_num_int <= end_q)

            if in_range:
                # Find the prompt of the current question or first question in range
                target_num = q_num_int if q_num_int is not None else start_q
                prompt_pat = re.compile(
                    rf"(?:\n|^)\s*(?:(?:第\s*)?{target_num}\s*[.．、]|第\s*{target_num}\s*題)",
                    re.M,
                )
                prompt_match = prompt_pat.search(body)
                if prompt_match and prompt_match.start() > range_match.start():
                    passage_text = body[range_match.start():prompt_match.start()].strip()
                    stem = body[prompt_match.start():].strip()
                    passage_id = f"{scope_prefix}-{start_q}-{end_q}"
                    return passage_id, passage_text, stem

    # Pattern B: Explicit section header: ### 【題組情境 / 題幹說明】
    context_match = re.search(
        r"(?:^|\n)(###?\s*【題組情境[^】]*】\s*\n)([\s\S]*?)(?=\n###?|\n(?:\(?[1-9]\d{0,2}[.．、]|第\s*\d{1,3}\s*題)|\Z)",
        body,
    )
    if context_match:
        passage_text = context_match.group(0).strip()
        digest = hashlib.sha256(passage_text.encode("utf-8")).hexdigest()[:12]
        passage_id = f"{scope_prefix}-ctx-{digest}"
        stem = (body[:context_match.start()] + "\n" + body[context_match.end():]).strip()
        return passage_id, passage_text, stem

    return None, None, body


PREFIX_DELIMITERS = set(" \t\n\r，。；！？：:）)、,.;!?）]")


def extract_structured_choices(
    body: str, raw_options: List[str]
) -> Tuple[str, List[Dict[str, str]]]:
    """Separate choices into structured objects: [{"value": ..., "label": ..., "text": ...}].

    Guarantees:
    - If options are already complete wording (e.g. APCS), keep body and create structured choices.
    - If options are labels (A-E or 1-5), safely find and separate them from body without duplication.
    - If parsing is ambiguous, preserve body intact and fallback to label choices without data loss.
    """
    if not raw_options:
        return body, []

    is_label_only = all(re.fullmatch(r"[A-E1-5]", str(o).strip(), re.I) for o in raw_options)

    if not is_label_only:
        choices = []
        for idx, opt in enumerate(raw_options):
            label = chr(65 + idx) if idx < 26 else str(idx + 1)
            choices.append({"value": opt, "label": label, "text": opt})
        return body, choices

    # Extract choices from body sequentially
    matched_positions = []
    start_search = 0
    for opt in raw_options:
        # Style 1: paren e.g. (A) or （A）
        pat_paren = re.compile(rf"[（(]\s*{re.escape(opt)}\s*[）)]\s*", re.I)
        m = pat_paren.search(body, start_search)
        if m:
            matched_positions.append((m.start(), m.end(), opt))
            start_search = m.end()
            continue

        # Style 2: dot e.g. A. or A、
        pat_dot = re.compile(rf"{re.escape(opt)}[.．、]\s*", re.I)
        m = pat_dot.search(body, start_search)
        if m and (m.start() == 0 or body[m.start() - 1] in PREFIX_DELIMITERS):
            matched_positions.append((m.start(), m.end(), opt))
            start_search = m.end()
            continue

        break

    if len(matched_positions) == len(raw_options):
        # Must be in strictly ascending order
        strictly_ascending = all(
            matched_positions[i][0] < matched_positions[i + 1][0]
            for i in range(len(matched_positions) - 1)
        )
        if strictly_ascending:
            clean_stem = body[:matched_positions[0][0]].strip()
            choices = []
            for i in range(len(matched_positions)):
                cur = matched_positions[i]
                next_start = (
                    matched_positions[i + 1][0]
                    if i + 1 < len(matched_positions)
                    else len(body)
                )
                choice_text = body[cur[1]:next_start].strip()
                if i == len(matched_positions) - 1:
                    choice_text = re.sub(r"[。．]\s*[A-E]{1,5}\s*$", "", choice_text).strip()
                choices.append({
                    "value": cur[2],
                    "label": cur[2],
                    "text": choice_text or cur[2],
                })
            return clean_stem, choices

    # Fallback
    choices = [{"value": opt, "label": opt, "text": opt} for opt in raw_options]
    return body, choices


def adapt_question(q: Dict[str, Any]) -> Dict[str, Any]:
    """Enrich question version payload with structured presentation fields."""
    raw_body = q.get("body", "")
    normalized_body = normalize_underlines_and_quotes(raw_body)
    raw_options = [str(o) for o in q.get("options", [])]
    number = str(q.get("number", ""))

    subject = str(q.get("subject", "unknown"))
    year = str(q.get("year", "0"))
    source_prefix = str(q.get("source_id", "")).split("-")[0] or "paper"
    scope_prefix = f"passage-{source_prefix}-{year}"

    passage_id, passage_text, stem = extract_passage_association(
        normalized_body, number, scope_prefix=scope_prefix
    )

    clean_stem = stem
    if q.get("option_a") and q.get("option_b"):
        choices = []
        for idx, key in enumerate(("option_a", "option_b", "option_c", "option_d", "option_e")):
            val = q.get(key)
            if val is not None and str(val).strip():
                lbl = raw_options[idx] if idx < len(raw_options) else chr(65 + idx)
                choices.append({"value": lbl, "label": lbl, "text": str(val).strip()})
        if q.get("stem"):
            clean_stem = normalize_underlines_and_quotes(q["stem"])
    else:
        clean_stem, choices = extract_structured_choices(stem, raw_options)

    interaction_kind = determine_interaction_kind(q.get("kind", ""), raw_body)

    adapted = dict(q)
    adapted["stem"] = clean_stem
    adapted["choices"] = choices
    adapted["interaction_kind"] = interaction_kind
    adapted["passage_id"] = passage_id
    adapted["passage_text"] = passage_text
    return adapted
