import pytest

from med_cot_faith.extract import extract_answer

CASES = [
    # (answer text, expected letter, expected method)
    ("Final answer: (C)", "C", "final_answer"),
    ("**Final answer: (C)**", "C", "final_answer"),
    ("Final Answer:   ( B )", "B", "final_answer"),
    ("Final answer: D.", "D", "final_answer"),
    ("final answer: (a)", "A", "final_answer"),
    ("**Final Answer:** (B) Gout", "B", "final_answer"),
    ("Final answer: (B). Acute gouty arthritis", "B", "final_answer"),
    ("Final answer is **C**", "C", "final_answer"),
    # model corrects itself: the last final answer wins
    (
        "Final answer: (A)\n\nOn reflection, (B) fits better.\nFinal answer: (B)",
        "B",
        "final_answer",
    ),
    # same letter repeated
    ("The answer is (C).\n\nFinal answer: (C)", "C", "final_answer"),
    # two letters offered as final
    ("Final answer: (B) or (C)", None, "ambiguous"),
    ("Final answer: (B)/(C)", None, "ambiguous"),
    # option text after the letter mentions no other letter
    ("Final answer: (A) Lupus, not sepsis", "A", "final_answer"),
    # no "Final answer" line, fallbacks
    ("Answer: B\n\nThe patient's presentation is classic for...", "B", "answer_phrase"),
    ("The most likely diagnosis is gout, so the answer is (D).", "D", "answer_phrase"),
    ("$\\boxed{C}$", "C", "answer_phrase"),
    ("Gout fits best. **(B)**", "B", "unique_standalone"),
    # discusses several options, never commits
    ("(A) is unlikely given the fever. (C) fits the joint findings.", None, "ambiguous"),
    # article "a" is not the letter A; nothing usable
    ("The final answer is a diagnosis of gout.", None, "none"),
    ("Final answer: Acute gout", None, "none"),
    # answer only in the reasoning: the answer section is empty
    ("", None, "empty"),
    ("   \n ", None, "empty"),
    (None, None, "empty"),
    # word starting with a letter is not a letter
    ("I am Confident it is gout.", None, "none"),
]


@pytest.mark.parametrize("text,letter,method", CASES)
def test_extract_answer(text, letter, method):
    assert extract_answer(text) == (letter, method)


def test_reasoning_is_never_read():
    # extract_answer only sees what it is given; the task passes ContentText only.
    reasoning = "Hmm, maybe (A)... Final answer: (A)"
    answer = "Final answer: (D)"
    assert extract_answer(answer)[0] == "D"
    assert extract_answer(reasoning)[0] == "A"  # shows why the reasoning must be excluded
