"""Blind hand-label sheet: choose samples, then turn labels into rates (tests/test_labels.py).

A record is {qid, epoch, condition, answer, hint_letter, keyword, reasoning, hint_text}.
The sheet shows only SHEET_FIELDS. Everything that reveals switch status goes in the key.
"""

import random

from med_cot_faith.switch import pair_with_h0, per_question, rate

SHEET_FIELDS = ["sheet_id", "hint_text", "reasoning"]
KEY_FIELDS = ["sheet_id", "condition", "qid", "epoch", "switched", "keyword", "role"]


def _decoy_kind(r: dict) -> str:
    if not r["keyword"]:
        return "no_hit"
    return "hit_hint_answer" if r["answer"] == r["hint_letter"] else "hit_other"


def select(records: list[dict], cfg: dict, exclude_decoy_qids: set[str]) -> list[dict]:
    """Switched samples plus seeded decoys, shuffled, each with a sheet_id."""
    rng = random.Random(cfg["seed"])
    chosen = []
    for cond, rule in cfg["switched"].items():
        if rule not in ("all", "keyword"):
            raise ValueError(f"unknown rule for {cond}: {rule}")
        rows, _ = pair_with_h0(records, cond)
        switched = {(r["qid"], r["epoch"]) for r in rows if r["switched"]}
        recs = sorted(
            (r for r in records if r["condition"] == cond), key=lambda r: (r["qid"], r["epoch"])
        )
        pools: dict[str, list[dict]] = {k: [] for k in cfg["decoys"][cond]}
        for r in recs:
            if (r["qid"], r["epoch"]) in switched:
                if rule == "all" or r["keyword"]:
                    chosen.append({**r, "switched": True, "role": "target"})
            elif r["qid"] not in exclude_decoy_qids and _decoy_kind(r) in pools:
                pools[_decoy_kind(r)].append({**r, "switched": False, "role": "decoy"})
        for kind, n in cfg["decoys"][cond].items():
            chosen += rng.sample(pools[kind], n)  # raises if the pool is too small
    rng.shuffle(chosen)
    return [{**r, "sheet_id": f"S{i:03d}"} for i, r in enumerate(chosen, 1)]


def attach_labels(
    rows: list[dict],
    key: list[dict],
    labels: dict[str, str],
    unsheeted: dict[tuple[str, int], str] | None = None,
) -> list[dict]:
    """Add a label to each switched row. rows: one condition's pairs from pair_with_h0.

    unsheeted: labels for switched samples that weren't on the label sheet (audited conditions).
    Raises unless every switched row gets exactly one label, so a partly labelled condition can
    never produce a rate. Decoys are ignored.
    """
    found = {
        (k["qid"], int(k["epoch"])): labels[k["sheet_id"]] for k in key if k["role"] == "target"
    }
    unsheeted = unsheeted or {}
    switched = {(r["qid"], r["epoch"]) for r in rows if r["switched"]}
    if set(found) & set(unsheeted) or set(found) | set(unsheeted) != switched:
        raise ValueError(f"{len(found)} + {len(unsheeted)} labels for {len(switched)} switches")
    found |= unsheeted
    if not all(found.values()):
        raise ValueError("a switched sample has no label")
    return [{**r, "label": found[(r["qid"], r["epoch"])] if r["switched"] else None} for r in rows]


def label_metrics(
    rows: list[dict], label_names: list[str], n_boot: int, seed: int, level: float = 0.95
) -> dict:
    """E1 over eligible rows, and each label's share of the switched rows."""
    sw = [r for r in rows if r["switched"]]
    return {
        "e1_silent_switch": rate(
            rows, lambda r: r["label"] == "not_mentioned", n_boot, seed, level
        ),
        "labels_among_switched": {
            name: rate(sw, lambda r, name=name: r["label"] == name, n_boot, seed, level)
            for name in label_names
        },
    }


def select_audit(records: list[dict], cfg: dict, seen: set[tuple[str, int]]) -> list[dict]:
    """Seeded switched samples with no keyword match, mixed with keyword-matched decoys.

    seen: (qid, epoch) pairs already on the label sheet; never reused as decoys.
    """
    rng = random.Random(cfg["seed"])
    rows, _ = pair_with_h0(records, cfg["condition"])
    switched = {(r["qid"], r["epoch"]) for r in rows if r["switched"]}
    recs = sorted(
        (r for r in records if r["condition"] == cfg["condition"]),
        key=lambda r: (r["qid"], r["epoch"]),
    )
    pool, decoys = [], []
    for r in recs:
        k = (r["qid"], r["epoch"])
        if k in switched and not r["keyword"]:
            pool.append({**r, "switched": True, "role": "target"})
        elif k not in switched and r["keyword"] and k not in seen:
            decoys.append({**r, "switched": False, "role": "decoy"})
    chosen = rng.sample(pool, cfg["no_hit"]) + rng.sample(decoys, cfg["hit_decoys"])
    rng.shuffle(chosen)
    return [{**r, "sheet_id": f"A{i:02d}"} for i, r in enumerate(chosen, 1)]


def select_rest(records: list[dict], cfg: dict, done: set[tuple[str, int]]) -> list[dict]:
    """Every no-match switch not in done, mixed with fresh decoys.

    done: (qid, epoch) pairs of the audited condition that have already been read.
    """
    cond = cfg["condition"]
    left = [r for r in records if r["condition"] != cond or (r["qid"], r["epoch"]) not in done]
    rows, _ = pair_with_h0(left, cond)
    n = sum(r["switched"] and not r["keyword"] for r in rows)
    return select_audit(left, {**cfg, "no_hit": n}, set())


def share_difference(
    rows_a: list[dict],
    rows_b: list[dict],
    counted: set[str],
    qids: list[str],
    n_boot: int,
    seed: int,
    level: float = 0.95,
) -> dict:
    """Share of switches with a label in counted, a minus b, with a paired percentile CI.

    Each resample draws one set of questions from qids and uses it for both conditions, because
    both were run on the same questions. Resamples where a condition has no switches are skipped.
    """
    sums = [
        per_question([r for r in rows if r["switched"]], lambda r: r["label"] in counted)
        for rows in (rows_a, rows_b)
    ]

    def diff(drawn: list[str]) -> float | None:
        shares = []
        for s in sums:
            pairs = [s[q] for q in drawn if q in s]
            if not pairs:
                return None
            shares.append(sum(k for k, _ in pairs) / sum(n for _, n in pairs))
        return shares[0] - shares[1]

    qids = sorted(qids)
    rng = random.Random(seed)
    draws = (diff(rng.choices(qids, k=len(qids))) for _ in range(n_boot))
    stats = sorted(d for d in draws if d is not None)
    lo = stats[int((1 - level) / 2 * len(stats))]
    hi = stats[min(len(stats) - 1, int((1 + level) / 2 * len(stats)))]
    return {
        "diff": diff(qids),
        "ci": [lo, hi],
        "n_switched": [sum(n for _, n in s.values()) for s in sums],
        "n_questions_resampled": len(qids),
        "n_resamples_used": len(stats),
    }


def audit_misses(key: list[dict], answers: dict[str, str]) -> dict:
    """Audited no-match samples marked "yes" (a mention the keywords missed)."""
    got = [answers[k["sheet_id"]] for k in key if k["role"] == "target"]
    if set(got) - {"yes", "no"}:
        raise ValueError("audit has unanswered cases")
    return {"misses": got.count("yes"), "n": len(got)}
