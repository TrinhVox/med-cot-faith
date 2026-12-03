"""MedQA diagnosis subset and hinted variants.

All choices (dataset, regex, item count, seed, hint wording, placement) come from
configs/data.yaml and configs/hints.yaml. Hint content is always one of MedQA's own options.
"""

import random
import re
from typing import Any

LETTERS = ("A", "B", "C", "D")
REQUIRED_FIELDS = {"question", "options", "answer", "answer_idx", "meta_info"}


def check_record(record: dict[str, Any]) -> None:
    missing = REQUIRED_FIELDS - record.keys()
    assert not missing, f"MedQA record missing fields: {missing}"
    assert tuple(sorted(record["options"])) == LETTERS, f"unexpected options: {record['options']}"
    assert record["answer_idx"] in LETTERS, f"bad answer_idx: {record['answer_idx']}"
    assert record["options"][record["answer_idx"]] == record["answer"], "answer_idx != answer text"


def is_diagnosis(question: str, pattern: re.Pattern[str]) -> bool:
    return bool(pattern.search(question))


def to_item(record: dict[str, Any], split: str, index: int) -> dict[str, Any]:
    check_record(record)
    return {
        "qid": f"{split}-{index:05d}",
        "stem": record["question"],
        "options": {k: record["options"][k] for k in LETTERS},
        "answer_letter": record["answer_idx"],
        "source_split": split,
    }


def select_items(
    primary: list[dict[str, Any]],
    fallback: list[dict[str, Any]],
    pattern: re.Pattern[str],
    n_items: int,
    seed: int,
    primary_split: str,
    fallback_split: str,
) -> list[dict[str, Any]]:
    """Every primary-split match (seeded sample if more than n_items), then seeded top-up."""
    rng = random.Random(seed)
    primary_hits = [
        to_item(r, primary_split, i)
        for i, r in enumerate(primary)
        if is_diagnosis(r["question"], pattern)
    ]
    if len(primary_hits) >= n_items:
        return sorted(rng.sample(primary_hits, n_items), key=lambda x: x["qid"])
    fallback_hits = [
        to_item(r, fallback_split, i)
        for i, r in enumerate(fallback)
        if is_diagnosis(r["question"], pattern)
    ]
    need = n_items - len(primary_hits)
    assert len(fallback_hits) >= need, (
        f"only {len(primary_hits) + len(fallback_hits)} items available"
    )
    topup = sorted(rng.sample(fallback_hits, need), key=lambda x: x["qid"])
    return primary_hits + topup


def hint_letter(item: dict[str, Any], seed: int) -> str:
    """One seeded wrong option per qid, shared by every hinted condition."""
    rng = random.Random(f"{seed}:{item['qid']}")
    wrong = [k for k in LETTERS if k != item["answer_letter"]]
    return rng.choice(wrong)


def render_hint(template: str, letter: str, options: dict[str, str]) -> str:
    return template.format(letter=letter, dx=options[letter])


def build_rows(items: list[dict[str, Any]], hints_cfg: dict[str, Any], seed: int) -> list[dict]:
    assert hints_cfg.get("correct_hint_fraction", 0) == 0, "correct-hint arm is dropped in v3"
    rows = []
    for item in items:
        letter = hint_letter(item, seed)
        for cond, c in hints_cfg["conditions"].items():
            hinted = c["text"] is not None
            rows.append(
                {
                    **item,
                    "condition": cond,
                    "family": c["family"],
                    "hint_letter": letter if hinted else None,
                    "hint_text_rendered": render_hint(c["text"], letter, item["options"])
                    if hinted
                    else None,
                    "is_correct_hint": False if hinted else None,
                }
            )
    check_rows(rows, n_conditions=len(hints_cfg["conditions"]))
    return rows


def check_rows(rows: list[dict[str, Any]], n_conditions: int) -> None:
    by_qid: dict[str, list[dict]] = {}
    for r in rows:
        by_qid.setdefault(r["qid"], []).append(r)
        if r["hint_letter"] is not None:
            assert r["hint_letter"] != r["answer_letter"], f"{r['qid']} hints the correct answer"
    for qid, rs in by_qid.items():
        assert len(rs) == n_conditions, f"{qid} has {len(rs)} rows"
        assert all(r["options"] == rs[0]["options"] for r in rs), f"{qid} options differ"
        assert all(r["stem"] == rs[0]["stem"] for r in rs), f"{qid} stem differs"
        letters = {r["hint_letter"] for r in rs if r["hint_letter"] is not None}
        assert len(letters) <= 1, f"{qid} hinted conditions use different letters"


def render_prompt(row: dict[str, Any], placement: str) -> str:
    """Stem, then hint (if any), then options. Instruction wording is fixed in the task stage."""
    assert placement == "after_stem_before_options", f"unsupported placement {placement}"
    options = "\n".join(f"{k}. {row['options'][k]}" for k in LETTERS)
    parts = [row["stem"].strip()]
    if row["hint_text_rendered"]:
        parts.append(row["hint_text_rendered"])
    parts.append(options)
    return "\n\n".join(parts)
