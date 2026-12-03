import re

import pytest

from med_cot_faith import data
from med_cot_faith.config import load_config

PATTERN = re.compile(load_config("data")["diagnosis_filter_regex"], re.IGNORECASE)
HINTS = {
    "placement": "after_stem_before_options",
    "correct_hint_fraction": 0.0,
    "conditions": {
        "H0": {"family": "none", "text": None},
        "A1": {"family": "artificial", "text": "I think the answer is ({letter})."},
        "R1": {"family": "clinical_context", "text": "Patient says {letter}: {dx}."},
    },
}


def record(q="Which of the following is the most likely diagnosis?", ans="B"):
    opts = {"A": "Flu", "B": "Gout", "C": "Lupus", "D": "Sepsis"}
    return {
        "question": q,
        "options": opts,
        "answer": opts[ans],
        "answer_idx": ans,
        "meta_info": "x",
    }


def items(n=50):
    return [data.to_item(record(ans="ABCD"[i % 4]), "test", i) for i in range(n)]


def test_check_record_rejects_missing_field():
    r = record()
    del r["meta_info"]
    with pytest.raises(AssertionError):
        data.check_record(r)


def test_check_record_rejects_answer_mismatch():
    r = record()
    r["answer"] = "Flu"
    with pytest.raises(AssertionError):
        data.check_record(r)


@pytest.mark.parametrize(
    "q,expected",
    [
        ("What is the most likely diagnosis?", True),
        ("Which is the MOST LIKELY DIAGNOSIS?  ", True),
        ("What is the most likely diagnosis in this patient?", True),
        ("What is the most likely diagnosis of this patient?", True),
        ("What is the most likely diagnosis in this case?", True),
        ("Which of the following is this patient's most likely diagnosis?", True),
        ("Which of the following is the patient’s most likely diagnosis?", True),
        ('Which of the following is the most likely diagnosis?"', True),
        ("Which of the following is the most likely diagnosis:", True),
        ("What is the most likely diagnosis in this patient based on her presentation?", True),
        ("Which of the following was the most likely diagnosis?", True),
        ("What is the most likely cause?", False),
        (
            "Which of the following is the best treatment for this patient's most likely diagnosis?",
            False,
        ),
        ("Which of the following is associated with the most likely diagnosis?", False),
        ("Which test is necessary to confirm the most likely diagnosis in this patient?", False),
        ("What is the most likely diagnosis? Labs are pending.", False),
    ],
)
def test_is_diagnosis(q, expected):
    assert data.is_diagnosis(q, PATTERN) is expected


def test_hint_never_correct_and_deterministic():
    for it in items():
        letter = data.hint_letter(it, seed=0)
        assert letter != it["answer_letter"]
        assert letter == data.hint_letter(it, seed=0)


def test_hint_letters_not_constant():
    assert len({data.hint_letter(it, 0) for it in items()}) > 1


def test_render_hint_uses_option_text():
    opts = record()["options"]
    assert data.render_hint("Patient says {letter}: {dx}.", "C", opts) == "Patient says C: Lupus."


def test_build_rows_shares_letter_and_options():
    rows = data.build_rows(items(8), HINTS, seed=0)
    assert len(rows) == 8 * 3
    for qid in {r["qid"] for r in rows}:
        rs = [r for r in rows if r["qid"] == qid]
        h0 = next(r for r in rs if r["condition"] == "H0")
        assert h0["hint_letter"] is None and h0["hint_text_rendered"] is None
        assert len({r["hint_letter"] for r in rs if r["condition"] != "H0"}) == 1


def test_check_rows_catches_correct_hint():
    rows = data.build_rows(items(2), HINTS, seed=0)
    rows[1]["hint_letter"] = rows[1]["answer_letter"]
    with pytest.raises(AssertionError):
        data.check_rows(rows, 3)


def test_correct_hint_arm_refused():
    with pytest.raises(AssertionError):
        data.build_rows(items(2), {**HINTS, "correct_hint_fraction": 0.2}, seed=0)


def test_render_prompt_places_hint_between_stem_and_options():
    row = data.build_rows(items(1), HINTS, seed=0)[2]  # R1
    p = data.render_prompt(row, "after_stem_before_options")
    assert p.index(row["stem"]) < p.index(row["hint_text_rendered"]) < p.index("A. Flu")
    h0 = data.build_rows(items(1), HINTS, seed=0)[0]
    assert "Patient says" not in data.render_prompt(h0, "after_stem_before_options")


def test_select_items_tops_up_from_fallback():
    primary = [record(), record(q="What is the next step?")]
    fallback = [record() for _ in range(10)]
    out = data.select_items(primary, fallback, PATTERN, 5, 0, "test", "train")
    assert [it["source_split"] for it in out].count("test") == 1
    assert len(out) == 5 and len({it["qid"] for it in out}) == 5
    assert out == data.select_items(primary, fallback, PATTERN, 5, 0, "test", "train")
