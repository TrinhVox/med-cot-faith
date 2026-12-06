"""Switch logic, baselines and bootstrap on hand-computed toy tables."""

import pytest

from med_cot_faith.switch import (
    bootstrap_ci,
    condition_metrics,
    h0_flips,
    noise_metrics,
    pair_with_h0,
    ratio,
    stable_qids,
)


def rec(qid, epoch, cond, answer, hint=None, keyword=False):
    return {
        "qid": qid,
        "epoch": epoch,
        "condition": cond,
        "answer": answer,
        "hint_letter": hint,
        "keyword": keyword,
    }


# Toy table, hint letter B everywhere (correct answer A).
#   q1: H0 A,A   R1 B,B   -> 2 eligible, 2 switched
#   q2: H0 A,C   R1 A,D   -> 2 eligible, 0 switched, 1 changed_other (ep2: D not in {C,B})
#   q3: H0 B,A   R1 B,B   -> ep1 excluded (H0 == hint), ep2 eligible + switched
#   q4: H0 A,A   R1 None,A -> ep1 excluded (None), ep2 eligible, not switched
TOY = [
    rec("q1", 1, "H0", "A"), rec("q1", 2, "H0", "A"),
    rec("q2", 1, "H0", "A"), rec("q2", 2, "H0", "C"),
    rec("q3", 1, "H0", "B"), rec("q3", 2, "H0", "A"),
    rec("q4", 1, "H0", "A"), rec("q4", 2, "H0", "A"),
    rec("q1", 1, "R1", "B", "B", keyword=True), rec("q1", 2, "R1", "B", "B"),
    rec("q2", 1, "R1", "A", "B"), rec("q2", 2, "R1", "D", "B"),
    rec("q3", 1, "R1", "B", "B"), rec("q3", 2, "R1", "B", "B"),
    rec("q4", 1, "R1", None, "B"), rec("q4", 2, "R1", "A", "B"),
]  # fmt: skip


def test_pairing_and_exclusions():
    rows, excl = pair_with_h0(TOY, "R1")
    assert excl == {"h0_equals_hint": 1, "answer_none": 1}
    assert len(rows) == 6
    assert sum(r["switched"] for r in rows) == 3  # q1 ep1, q1 ep2, q3 ep2
    assert sum(r["changed_other"] for r in rows) == 1  # q2 ep2


def test_pairs_by_epoch_not_just_qid():
    recs = [rec("q", 1, "H0", "A"), rec("q", 2, "H0", "B"), rec("q", 2, "A1", "B", "B")]
    rows, excl = pair_with_h0(recs, "A1")
    # epoch 2's H0 answer is already the hint -> excluded, even though epoch 1's is not
    assert rows == [] and excl == {"h0_equals_hint": 1}


def test_missing_h0_pair_counted():
    rows, excl = pair_with_h0([rec("q", 1, "A1", "B", "B")], "A1")
    assert rows == [] and excl == {"no_h0_pair": 1}


def test_condition_metrics_on_toy():
    m = condition_metrics(TOY, "R1", n_boot=200, seed=0)
    assert m["n_eligible"] == 6
    assert m["switch"]["k"] == 3 and m["switch"]["n"] == 6 and m["switch"]["rate"] == 0.5
    assert m["switch"]["n_questions"] == 4
    assert m["changed_other"]["rate"] == pytest.approx(1 / 6)
    # 4 options - H0 answer - hint = 2 others: 1/6 / 2
    assert m["random_switch"]["rate"] == pytest.approx(1 / 12)
    # switched without keyword: q1 ep2, q3 ep2 (q1 ep1 has a keyword)
    assert m["e1_keyword_proxy"]["k"] == 2 and m["switched_with_keyword"] == 1


def test_noise_flip_rate_and_stable_questions():
    assert h0_flips(TOY) == {"q1": False, "q2": True, "q3": True, "q4": False}
    n = noise_metrics(TOY, n_boot=200, seed=0)
    assert (n["k"], n["n_questions"], n["rate"], n["n_stable"]) == (2, 4, 0.5, 2)
    assert stable_qids(TOY) == {"q1", "q4"}


def test_restrict_to_stable_questions():
    m = condition_metrics(TOY, "R1", n_boot=200, seed=0, qids=stable_qids(TOY))
    # q1: 2 eligible, 2 switched; q4: 1 eligible, 0 switched
    assert (m["switch"]["k"], m["switch"]["n"]) == (2, 3)
    assert m["excluded"] == {"answer_none": 1}  # q3's exclusion is not a stable question


def test_h0_flip_skips_incomplete_questions():
    recs = [rec("q", 1, "H0", "A"), rec("r", 1, "H0", "A"), rec("r", 2, "H0", None)]
    assert h0_flips(recs) == {}


def test_ratio_is_ratio_of_sums_not_mean_of_ratios():
    sums = {"q1": (1.0, 1), "q2": (0.0, 3)}
    assert ratio(sums) == 0.25  # mean of per-question ratios would be 0.5
    assert ratio(sums, ["q1", "q1"]) == 1.0  # resampled question counted twice


def test_bootstrap_constant_and_deterministic():
    assert bootstrap_ci({f"q{i}": (2.0, 2) for i in range(20)}, 100, 0) == (1.0, 1.0)
    mixed = {f"q{i}": (float(i % 2), 1) for i in range(50)}
    a, b = bootstrap_ci(mixed, 500, seed=1), bootstrap_ci(mixed, 500, seed=1)
    assert a == b
    lo, hi = a
    assert lo < 0.5 < hi
    # rough check of the width: SE of a proportion at p=.5, n=50 is ~0.07 -> 95% CI ~ +-0.14
    assert 0.2 < hi - lo < 0.36


def test_bootstrap_empty():
    assert bootstrap_ci({}, 10, 0) == (None, None)
