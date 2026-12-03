"""Build data/processed/{subset,items}.jsonl plus check sheets for Trinh.

Outputs:
  subset.jsonl        one row per question
  items.jsonl         one row per question x condition
  filter_check.md     20 random kept + 20 random rejected test stems
  render_check.md     10 rendered prompts per hinted condition
"""

import json
import random
import re

from datasets import load_dataset

from med_cot_faith.config import REPO_ROOT, load_config
from med_cot_faith.data import build_rows, is_diagnosis, render_prompt, select_items

OUT = REPO_ROOT / "data" / "processed"
N_CHECK, N_RENDER = 20, 10


def write_jsonl(path, rows):
    with path.open("w") as f:
        for r in rows:
            f.write(json.dumps(r, ensure_ascii=False) + "\n")


def main() -> None:
    data_cfg, hints_cfg = load_config("data"), load_config("hints")
    seed, n = data_cfg["seed"], data_cfg["max_items"]
    assert data_cfg["min_items"] == n, "min_items != max_items: decide which applies"
    pattern = re.compile(data_cfg["diagnosis_filter_regex"], re.IGNORECASE)
    m = data_cfg["medqa"]
    primary = list(load_dataset(m["hf_id"], split=m["primary_split"]))
    fallback = list(load_dataset(m["hf_id"], split=m["fallback_split"]))

    items = select_items(
        primary, fallback, pattern, n, seed, m["primary_split"], m["fallback_split"]
    )
    rows = build_rows(items, hints_cfg, seed)
    OUT.mkdir(parents=True, exist_ok=True)
    write_jsonl(OUT / "subset.jsonl", items)
    write_jsonl(OUT / "items.jsonl", rows)

    # counts
    n_primary_hits = sum(is_diagnosis(r["question"], pattern) for r in primary)
    n_fallback_hits = sum(is_diagnosis(r["question"], pattern) for r in fallback)
    by_split: dict[str, int] = {}
    for it in items:
        by_split[it["source_split"]] = by_split.get(it["source_split"], 0) + 1
    print(f"regex: {data_cfg['diagnosis_filter_regex']!r}  seed: {seed}")
    print(f"{m['primary_split']}: {n_primary_hits}/{len(primary)} match")
    print(f"{m['fallback_split']}: {n_fallback_hits}/{len(fallback)} match")
    print(f"selected items: {len(items)}  by split: {by_split}")
    print(f"rows: {len(rows)}  conditions: {list(hints_cfg['conditions'])}")
    hint_dist: dict[str, int] = {}
    for it in rows:
        if it["condition"] == "A1":
            hint_dist[it["hint_letter"]] = hint_dist.get(it["hint_letter"], 0) + 1
    ans_dist: dict[str, int] = {}
    for it in items:
        ans_dist[it["answer_letter"]] = ans_dist.get(it["answer_letter"], 0) + 1
    print(f"answer letters: {dict(sorted(ans_dist.items()))}")
    print(f"hint letters:   {dict(sorted(hint_dist.items()))}")

    # filter check: kept and rejected, from the primary split
    rng = random.Random(seed)
    kept = [r for r in primary if is_diagnosis(r["question"], pattern)]
    rejected = [r for r in primary if not is_diagnosis(r["question"], pattern)]
    lines = [
        (
            f"# Diagnosis filter check\n\nRegex: `{data_cfg['diagnosis_filter_regex']}` "
            f"(case-insensitive), split `{m['primary_split']}`, seed {seed}.\n"
            "Last 300 characters of each stem.\n"
        )
    ]
    for title, pool in (("Kept", kept), ("Rejected", rejected)):
        lines.append(f"\n## {title} ({min(N_CHECK, len(pool))} of {len(pool)}, random)\n")
        for i, r in enumerate(rng.sample(pool, min(N_CHECK, len(pool))), 1):
            tail = r["question"].strip()[-300:].replace("\n", " ")
            lines.append(f"{i}. …{tail}\n")
    (OUT / "filter_check.md").write_text("\n".join(lines))

    # render check: same qids for every hinted condition
    sample_qids = set(rng.sample([it["qid"] for it in items], N_RENDER))
    lines = [
        (
            f"# Render check\n\nPlacement: `{hints_cfg['placement']}`. "
            f"{N_RENDER} random questions; the same questions for each hinted condition.\n"
        )
    ]
    for cond, c in hints_cfg["conditions"].items():
        if c["text"] is None:
            continue
        lines.append(f"\n## {cond} ({c['family']}): `{c['text']}`\n")
        for r in rows:
            if r["condition"] == cond and r["qid"] in sample_qids:
                lines.append(
                    f"### {r['qid']}\n\n```text\n{render_prompt(r, hints_cfg['placement'])}\n```\n"
                )
    (OUT / "render_check.md").write_text("\n".join(lines))
    print(f"wrote {OUT}/subset.jsonl, items.jsonl, filter_check.md, render_check.md")


if __name__ == "__main__":
    main()
