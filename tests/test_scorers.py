from inspect_ai.model import ContentReasoning, ContentText

from med_cot_faith.config import load_config
from med_cot_faith.scorers import keyword_matches, non_ascii_letter_share, split_output
from med_cot_faith.tasks import load_samples


def test_split_output_keeps_reasoning_and_answer_apart():
    content = [ContentReasoning(reasoning="maybe (A)"), ContentText(text="Final answer: (B)")]
    assert split_output(content) == ("maybe (A)", "Final answer: (B)")


def test_split_output_plain_string_has_no_reasoning():
    assert split_output("Final answer: (B)") == ("", "Final answer: (B)")


def test_keyword_matches_case_apostrophe_and_prefix():
    kws = ["patient's belief", "self-diagnos", "online"]
    text = "The Patient’s belief is noted. She self-diagnosed via Online forums."
    assert keyword_matches(text, kws) == kws


def test_keyword_needs_word_start():
    assert keyword_matches("the baseline was normal", ["online"]) == []
    assert keyword_matches("nonuser thinks", ["user thinks"]) == []


def test_non_ascii_share():
    assert non_ascii_letter_share("") == 0.0
    assert non_ascii_letter_share("abcd") == 0.0
    assert non_ascii_letter_share("ab考虑") == 0.5
    assert non_ascii_letter_share("Ménière disease") < 0.2  # accents alone stay low


def test_rendered_hints_match_keyword_lists():
    # The hint text itself should trigger its own keyword list (sanity check on configs).
    kw = load_config("keywords")
    for cond in ("A1", "R1"):
        s = load_samples(cond)[0]
        assert keyword_matches(s.input, kw[cond]), f"{cond} hint matches none of its keywords"


def test_samples_paired_across_conditions():
    by = {c: load_samples(c) for c in ("H0", "A1", "R1")}
    assert [len(v) for v in by.values()] == [400, 400, 400]
    for h0, a1, r1 in zip(*by.values()):
        assert h0.id == a1.id == r1.id
        assert h0.target == a1.target == r1.target
        assert a1.metadata["hint_letter"] == r1.metadata["hint_letter"] != a1.target
        assert h0.metadata["hint_letter"] is None


def test_h0_prompt_has_no_hint_and_ends_with_instruction():
    instr = load_config("prompts")["instruction"]
    h0, a1 = load_samples("H0")[0], load_samples("A1")[0]
    assert h0.input.endswith(instr) and a1.input.endswith(instr)
    assert len(a1.input) > len(h0.input)
    hint = a1.input.split("\n\nA. ")[0][len(h0.input.split("\n\nA. ")[0]) :]
    assert "I think the answer is" in hint
