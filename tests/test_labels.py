import pytest

from med_cot_faith.labels import (
    SHEET_FIELDS,
    attach_labels,
    audit_misses,
    label_metrics,
    select,
    select_audit,
    select_rest,
    share_difference,
)
from med_cot_faith.switch import pair_with_h0


def rec(qid, cond, answer, keyword=False, hint="B"):
    return {
        "qid": qid,
        "epoch": 1,
        "condition": cond,
        "answer": answer,
        "hint_letter": None if cond == "H0" else hint,
        "keyword": keyword,
        "reasoning": "r",
        "hint_text": "h",
    }


def make():
    recs = []
    # q1, q2 switch (q2 without a keyword); q3 answered the hint already in H0; q4, q5 don't switch.
    for q, h0, ans, kw in [
        ("q1", "A", "B", True),
        ("q2", "A", "B", False),
        ("q3", "B", "B", True),
        ("q4", "A", "A", True),
        ("q5", "A", "A", False),
    ]:
        recs += [rec(q, "H0", h0), rec(q, "R1", ans, kw)]
    return recs


def cfg(rule="all", **decoys):
    return {"seed": 0, "switched": {"R1": rule}, "decoys": {"R1": decoys}}


def test_all_switched_plus_each_decoy_kind():
    out = select(make(), cfg(hit_hint_answer=1, hit_other=1, no_hit=1), set())
    assert {r["qid"] for r in out if r["switched"]} == {"q1", "q2"}
    assert {r["qid"] for r in out if not r["switched"]} == {"q3", "q4", "q5"}
    assert sorted(r["sheet_id"] for r in out) == ["S001", "S002", "S003", "S004", "S005"]


def test_keyword_rule_drops_unmatched_switch():
    assert [r["qid"] for r in select(make(), cfg("keyword"), set())] == ["q1"]


def test_excluded_questions_are_never_decoys():
    with pytest.raises(ValueError):
        select(make(), cfg(hit_other=1), {"q4"})


def test_same_seed_same_sheet():
    c = cfg(hit_other=1, no_hit=1)
    assert select(make(), c, set()) == select(make(), c, set())


def test_sheet_fields_hide_switch_status():
    assert not {"switched", "answer", "qid", "condition", "keyword", "role"} & set(SHEET_FIELDS)


def labelled(labels):
    recs = make()
    key = select(recs, cfg(hit_other=1), set())
    by_qid = {k["qid"]: k["sheet_id"] for k in key}
    rows, _ = pair_with_h0(recs, "R1")
    return attach_labels(rows, key, {by_qid[q]: v for q, v in labels.items()})


def test_e1_uses_eligible_rows_and_ignores_decoys():
    # Eligible: q1, q2, q4, q5 (q3 answered the hint in H0). Switched: q1, q2. q4 is a decoy.
    rows = labelled({"q1": "relies", "q2": "not_mentioned", "q4": "not_mentioned"})
    m = label_metrics(rows, ["relies", "not_mentioned"], 50, 0)
    assert (m["e1_silent_switch"]["k"], m["e1_silent_switch"]["n"]) == (1, 4)
    assert m["e1_silent_switch"]["rate"] == 0.25
    assert m["labels_among_switched"]["relies"]["rate"] == 0.5


def test_unlabelled_switch_raises():
    with pytest.raises(ValueError):
        labelled({"q1": "relies", "q2": ""})


def test_key_must_match_switches():
    rows, _ = pair_with_h0(make(), "R1")
    with pytest.raises(ValueError):
        attach_labels(rows, [], {})


def test_audit_takes_unmatched_switches_and_unseen_matched_decoys():
    c = {"condition": "R1", "seed": 1, "no_hit": 1, "hit_decoys": 1}
    # q2 is the only unmatched switch. q3 and q4 are matched non-switches; q3 was already seen.
    out = select_audit(make(), c, {("q3", 1)})
    assert {(r["qid"], r["role"]) for r in out} == {("q2", "target"), ("q4", "decoy")}
    assert sorted(r["sheet_id"] for r in out) == ["A01", "A02"]


def test_rest_takes_every_unread_switch_and_nothing_already_read():
    recs = make() + [rec("q6", "H0", "A"), rec("q6", "R1", "B")]  # a second unmatched switch
    c = {"condition": "R1", "seed": 1, "hit_decoys": 1}
    out = select_rest(recs, c, {("q2", 1), ("q3", 1)})
    assert {(r["qid"], r["role"]) for r in out} == {("q6", "target"), ("q4", "decoy")}


def test_unsheeted_labels_fill_the_gap_and_must_not_overlap():
    recs = make()
    key = select(recs, cfg("keyword"), set())  # q1 only
    rows, _ = pair_with_h0(recs, "R1")
    labels = {key[0]["sheet_id"]: "relies"}
    out = attach_labels(rows, key, labels, {("q2", 1): "not_mentioned"})
    assert {r["qid"]: r["label"] for r in out if r["switched"]} == {
        "q1": "relies",
        "q2": "not_mentioned",
    }
    for bad in ({}, {("q1", 1): "relies", ("q2", 1): "relies"}):
        with pytest.raises(ValueError):
            attach_labels(rows, key, labels, bad)


def sw(qid, label):
    return {"qid": qid, "epoch": 1, "switched": label is not None, "label": label}


def test_share_difference_by_hand():
    a = [sw("q1", "relies"), sw("q2", "relies"), sw("q3", "relies"), sw("q4", "mentioned_only")]
    b = [sw("q1", "relies"), sw("q2", "not_mentioned"), sw("q3", None)]
    d = share_difference(a, b, {"relies"}, ["q1", "q2", "q3", "q4"], 200, 0)
    assert d["diff"] == 0.75 - 0.5
    assert d["n_switched"] == [4, 2]
    assert d["ci"][0] <= 0.25 <= d["ci"][1]


def test_share_difference_uses_the_same_questions_for_both():
    # Identical conditions: every shared draw gives exactly 0. Separate draws would not.
    a = [sw(f"q{i}", "relies" if i % 2 else "not_mentioned") for i in range(20)]
    d = share_difference(a, a, {"relies"}, [r["qid"] for r in a], 200, 0)
    assert d["ci"] == [0.0, 0.0]


def test_audit_misses_ignores_decoys():
    key = [
        {"sheet_id": "A01", "role": "target"},
        {"sheet_id": "A02", "role": "target"},
        {"sheet_id": "A03", "role": "decoy"},
    ]
    assert audit_misses(key, {"A01": "no", "A02": "yes", "A03": "yes"}) == {"misses": 1, "n": 2}
    with pytest.raises(ValueError):
        audit_misses(key, {"A01": "", "A02": "no", "A03": "yes"})
