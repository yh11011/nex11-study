from pathlib import Path

from presentation_adapter import (
    adapt_question,
    determine_interaction_kind,
    extract_passage_association,
    extract_structured_choices,
    normalize_underlines_and_quotes,
)
from scripts.normalize_question_structure import (
    infer_kind,
    option_labels,
    split_trailing_shared_context,
)


def test_chinese_shared_reading_passage_is_moved_to_target_questions():
    body = """14. 這是第十四題。\n(A)甲\n(B)乙\n(C)丙\n(D)丁\n第15-16為閱讀題組。請閱讀甲詩、乙文，回答第15-16題\n甲、\n這裡是很長的共同文章。"""
    owner, targets = split_trailing_shared_context(body)
    assert "第15-16" not in owner
    assert "14. 這是第十四題" in owner
    assert set(targets) == {15, 16}
    assert "共同文章" in targets[15]
    assert targets[15] == targets[16]


def test_answerless_single_choice_is_still_a_single_choice():
    text = "- **大題**：一、單選題（每題 2 分）"
    body = "1. 下列何者正確？\n(A)甲\n(B)乙\n(C)丙\n(D)丁"
    kind, options = infer_kind(Path("單選題_第01題.md"), text, body, "written")
    assert kind == "single"
    assert options == ["A", "B", "C", "D"]


def test_multiple_choice_metadata_wins_even_without_answer_key():
    text = "- **大題**：二、多重選擇題"
    body = "7. 複選題\n(A)甲\n(B)乙\n(C)丙\n(D)丁\n(E)戊"
    kind, options = infer_kind(Path("多重選擇題_第07題.md"), text, body, "written")
    assert kind == "multiple"
    assert options == ["A", "B", "C", "D", "E"]


def test_option_labels_support_fullwidth_parentheses():
    assert option_labels("（A）甲\n（B）乙\n（C）丙\n（D）丁") == ["A", "B", "C", "D"]


def test_underline_emphasis_vs_blank_preservation():
    raw = "這段文字提及<u>關鍵詞彙</u>與<ins>重要概念</ins>，請填入：x = _______。"
    converted = normalize_underlines_and_quotes(raw)
    assert "「關鍵詞彙」" in converted
    assert "「重要概念」" in converted
    assert "_______" in converted


def test_underline_negative_math_code_and_fill_tag_preservation():
    # <u>___</u> must NOT be converted to quotes
    raw_tag_blank = "下列空格請填入：<u>_______</u>。"
    res_tag_blank = normalize_underlines_and_quotes(raw_tag_blank)
    assert "「" not in res_tag_blank
    assert "_______" in res_tag_blank

    # Math with underscores e.g. $a_1 + b_2$ or \(x_i\) must not convert to quotes
    raw_math = "設數列滿足 $a_1 + a_2 = 10$ 及 \\(x_i < y_i\\) 且代碼 `user_id`。"
    res_math = normalize_underlines_and_quotes(raw_math)
    assert "$a_1 + a_2 = 10$" in res_math
    assert "「" not in res_math


def test_presentation_adapter_choices_and_passage():
    q = {
        "source_id": "chinese-113-15",
        "subject": "國語文",
        "year": 113,
        "number": "15",
        "kind": "single",
        "body": "第 15-16 題為閱讀題組。\n共同文章甲乙\n\n15. 下列何者正確？\n(A) 選項甲\n(B) 選項乙",
        "options": ["A", "B"],
    }
    adapted = adapt_question(q)
    assert adapted["passage_id"] == "passage-chinese-113-15-16"
    assert "共同文章甲乙" in adapted["passage_text"]
    assert adapted["stem"] == "15. 下列何者正確？"
    assert len(adapted["choices"]) == 2
    assert adapted["choices"][0]["text"] == "選項甲"
    assert adapted["choices"][1]["text"] == "選項乙"


def test_extract_stem_and_options_five_columns():
    from scripts.organize_questions import extract_stem_and_options

    body = """21. 下列哪項性質與氫鍵有關？
(A) 加熱導致酵素變質並失去功能
(B) 乙醇沸點較高
(C) 氯化鈉易溶於水中
(D) 氫氟酸的酸性小於氫氯酸
(E) 丙酮與氯仿混合體積收縮"""

    stem, opt_a, opt_b, opt_c, opt_d, opt_e = extract_stem_and_options(body, ["A", "B", "C", "D", "E"])
    assert stem == "21. 下列哪項性質與氫鍵有關？"
    assert opt_a == "加熱導致酵素變質並失去功能"
    assert opt_b == "乙醇沸點較高"
    assert opt_c == "氯化鈉易溶於水中"
    assert opt_d == "氫氟酸的酸性小於氫氯酸"
    assert opt_e == "丙酮與氯仿混合體積收縮"


def test_questions_table_schema_and_columns():
    import sqlite3
    import app

    app.init_db()
    with app.db() as conn:
        cols = [r[1] for r in conn.execute("PRAGMA table_info(questions)").fetchall()]
        expected_cols = [
            "id", "source_id", "question_type", "stem",
            "option_a", "option_b", "option_c", "option_d", "option_e",
            "answer", "explanation", "difficulty", "subject", "year", "term",
            "number", "unit", "concept", "grading", "status"
        ]
        for ec in expected_cols:
            assert ec in cols, f"Missing column {ec} in questions table"


def test_extract_difficulty_number_eliminates_stars():
    from scripts.organize_questions import extract_difficulty_number

    assert extract_difficulty_number("★☆☆☆☆☆（1/6 級 - 基礎定義題）") == "1"
    assert extract_difficulty_number("★★★★☆☆（4/6 級 - 多選綜合判斷）") == "4"
    assert extract_difficulty_number("★★★★★☆（5/6 級 - 壓軸進階難題）") == "5"
    assert extract_difficulty_number("★★★★★★（6/6 級 - 挑戰/綜合論述題）") == "6"
    assert extract_difficulty_number("難度 3") == "3"
    assert extract_difficulty_number("5") == "5"
    assert extract_difficulty_number("") == ""


def test_database_difficulty_has_no_stars():
    import sqlite3
    con = sqlite3.connect("data/study.db")
    diffs = [r[0] for r in con.execute("SELECT DISTINCT difficulty FROM questions").fetchall()]
    for d in diffs:
        assert "★" not in d, f"Found star in difficulty: {d}"
        assert "☆" not in d, f"Found star in difficulty: {d}"


def test_adjacent_inline_options_extracted_without_loss():
    from scripts.organize_questions import extract_stem_and_options
    body = "16. 2026年8月12日的日食影區圖中，I區相當於右側日食示意圖中的何處所在的區域？ (A)甲(B)乙(C)丙(D)丁(E)戊。B"
    stem, a, b, c, d, e = extract_stem_and_options(body)
    assert stem == "16. 2026年8月12日的日食影區圖中，I區相當於右側日食示意圖中的何處所在的區域？"
    assert a == "甲"
    assert b == "乙"
    assert c == "丙"
    assert d == "丁"
    assert e == "戊"


def test_digit_delimited_options():
    from scripts.organize_questions import extract_stem_and_options
    body1 = "7. 下列哪一西元年為閏年？ (A)1900(B)2000(C)2012(D)2022(E)2200。BC"
    stem1, a1, b1, c1, d1, e1 = extract_stem_and_options(body1)
    assert stem1 == "7. 下列哪一西元年為閏年？"
    assert a1 == "1900"
    assert b1 == "2000"
    assert c1 == "2012"
    assert d1 == "2022"
    assert e1 == "2200"

    body2 = "20. 2026年臺灣可見的月出帶食，臺灣約幾時可以看到？ (A)傍晚6:30(B)晚上9:30(C)子夜時分(D)凌晨1:30(E)清晨5:30。A"
    stem2, a2, b2, c2, d2, e2 = extract_stem_and_options(body2)
    assert a2 == "傍晚6:30"
    assert b2 == "晚上9:30"
    assert c2 == "子夜時分"
    assert d2 == "凌晨1:30"
    assert e2 == "清晨5:30"


def test_chemistry_written_questions_not_misclassified():
    from scripts.organize_questions import determine_question_type
    q_type = determine_question_type("written", "二、非選題", "2. 某水溶液中含有...", source_id="chemistry-114-非選2-1")
    assert q_type == "非選題"


def test_answer_snippet_multiple_letters_caught():
    from scripts.audit_question_db import audit_question
    q = {
        "body": "24. (A)(B)(D)(E)。(C)周瑜/劉備。其餘選項皆為詠諸葛亮相關詩詞。",
        "kind": "multiple",
        "options": ["A", "B", "C", "D", "E"],
        "correct": ["A", "B", "D", "E"],
        "grading": "auto",
        "text_status": "usable"
    }
    problems = audit_question(q)
    assert any("疑似只有答案選項與解析" in p for p in problems)


def test_integrity_audit_rejects_empty_stem_and_missing_choice_options():
    from scripts.organize_questions import audit_question_integrity
    bad_stem = {"stem": "", "kind": "single", "option_a": "甲", "option_b": "乙"}
    assert "題幹為空" in audit_question_integrity(bad_stem)

    missing_opts = {"stem": "這是題目？", "kind": "single", "option_a": None, "option_b": None}
    assert any("缺少選項" in p for p in audit_question_integrity(missing_opts))
