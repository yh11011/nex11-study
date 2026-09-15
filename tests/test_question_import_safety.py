from scripts.extend_all_subjects import (
    answer_is_missing,
    likely_page,
    normalized_answer,
    question_body_issue,
    strip_trailing_leaked_choice,
)
from pathlib import Path
from scripts.audit_question_db import audit_question
from scripts.extract_question_text import enrich_question, usable_question_text


class FakePage:
    def __init__(self, text: str):
        self.text = text

    def get_text(self):
        return self.text


class FakeDoc(list):
    pass


def test_number_only_markdown_is_not_treated_as_a_question():
    assert question_body_issue("66. 67. 68. 69.") == "題目內容只有題號或標點"


def test_answer_material_inside_question_is_rejected():
    body = "參考答案\n66. victim\n67. route"
    assert "答案" in question_body_issue(body)


def test_answer_explanation_cannot_become_a_ready_prompt():
    body = "16. (D)。此為妻子嘲笑王生失敗的窘態。"
    assert not usable_question_text(body)
    question = {"body": body, "status": "ready"}
    enrich_question(Path("/no-source"), question, {})
    assert question["status"] == "disputed"
    assert question["text_status"] == "image_fallback"


def test_placeholder_answer_is_never_inferred_from_question_body():
    kind, correct, answer = normalized_answer(
        "詳見下方簡答對照表",
        "Choose the best answer. A",
        "單選題_第01題.md",
    )
    assert kind == "written"
    assert correct == []
    assert answer.startswith("請依原卷")


def test_explicit_answer_metadata_still_supports_auto_grading():
    kind, correct, answer = normalized_answer("C", "Choose the best answer.", "單選題_第01題.md")
    assert kind == "single"
    assert correct == ["C"]
    assert answer == "正確選項：C"


def test_leaked_trailing_choice_is_removed_without_using_it_as_answer():
    assert strip_trailing_leaked_choice("題目內容。 B") == "題目內容。"
    assert answer_is_missing("詳見下方簡答對照表")


def test_question_page_lookup_never_returns_answer_page():
    doc = FakeDoc([
        FakePage("66. The actual vocabulary sentence appears here."),
        FakePage("參考答案 66. victim 67. route"),
    ])
    pages = ["66.Theactualvocabularysentenceappearshere.", "參考答案66.victim67.route"]
    page = likely_page(doc, pages, "參考答案 66. victim", "66", forbidden_pages=[1])
    assert page == 0


def test_audit_rejects_bad_ready_content_and_missing_choice_labels():
    bad = {
        "body": "66. 67. 68. 69.", "kind": "single", "options": list("ABCD"),
        "correct": [], "grading": "record", "text_status": "usable",
    }
    assert audit_question(bad)
    missing_choices = {
        "body": "1. 下列何者正確？", "kind": "single", "options": list("ABCD"),
        "correct": [], "grading": "record", "text_status": "usable",
    }
    assert "選擇題題幹缺少可讀取的選項標記" in audit_question(missing_choices)
