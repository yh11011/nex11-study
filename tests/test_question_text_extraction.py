from scripts.extract_question_text import (
    body_is_generic,
    clean_text,
    has_private_use,
    page_question_text,
    usable_question_text,
)


def test_clean_text_keeps_question_content_and_normalizes_spacing():
    assert clean_text("  66.   The student ____ home.  \n\n  (A) went  ") == (
        "66. The student ____ home.\n(A) went"
    )


def test_pdf_symbol_private_use_characters_become_unicode_math_symbols():
    text = clean_text("f(\uf071) \uf03d sin \uf071 \uf02b \uf070，0 \uf0a3 \uf071 \uf0b3 \uf070")
    assert text == "f(θ) = sin θ + π，0 ≤ θ ≥ π"
    assert not has_private_use(text)


def test_number_only_source_is_not_usable_question_text():
    assert not usable_question_text("66. 67. 68. 69.")
    assert body_is_generic("來源逐題文字不完整，請依下方原卷作答第 66 題。")


def test_answer_page_text_is_not_usable_question_text():
    assert not usable_question_text("參考答案\n66. victim\n67. route")


def test_answer_explanation_masquerading_as_question_is_rejected():
    assert not usable_question_text("16. (D)。此為妻子嘲笑王生失敗的窘態。")
    assert body_is_generic("16. (D)。此為妻子嘲笑王生失敗的窘態。")


def test_extract_one_question_from_pdf_page_text():
    page = """
八、文意字彙
66. The accident left one v_____m seriously injured.
67. We took a different route home because the road was closed.
68. She showed some hesitation before answering.
"""
    result = page_question_text(page, "66")
    assert "66." in result
    assert "v_____m" in result
    assert "67." not in result
    assert usable_question_text(result)


def test_extract_lettered_question_from_pdf_page_text():
    page = "A. 求 sin x 的值。\nB. 求 cos x 的值。"
    assert page_question_text(page, "A") == "A. 求 sin x 的值。"
