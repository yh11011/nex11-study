from pathlib import Path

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
