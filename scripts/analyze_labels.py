"""E1 and label shares from Trinh's hand labels: results/<YYYYMMDD-HHMM>_label_rates_<desc>/.

Only conditions whose switched samples were all hand-labelled ("all" in configs/labelling.yaml) are
reported. A1 also needs its audit first.

  python scripts/analyze_labels.py results/20261224-1420_labels_main --desc r1
"""

import argparse
import csv
import hashlib
import json
from datetime import datetime
from pathlib import Path

from analyze_switch import git_info, load_records

from med_cot_faith.config import REPO_ROOT, load_config
from med_cot_faith.labels import attach_labels, label_metrics
from med_cot_faith.switch import condition_metrics, noise_metrics, pair_with_h0, stable_qids


def read_csv(path: Path) -> list[dict]:
    with path.open(newline="") as f:
        return list(csv.DictReader(f))


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("label_dir", type=Path)
    ap.add_argument("--desc", required=True)
    args = ap.parse_args()

    git = git_info()
    label_dir = args.label_dir.resolve()
    built = json.loads((label_dir / "resolved_config.json").read_text())
    cfg = built["labelling"]
    boot = load_config("scoring")["bootstrap"]
    b = (boot["n"], boot["seed"], boot["level"])
    label_file = label_dir / "label_page_labels.csv"
    labels = {r["sheet_id"]: r["label"] for r in read_csv(label_file)}
    if bad := set(labels.values()) - set(cfg["labels"]):
        raise ValueError(f"missing or unknown labels: {bad}")
    key = read_csv(label_dir / "KEY_do_not_open" / "label_key.csv")
    recs = load_records(REPO_ROOT / "results" / built["source_run"])
    stable = stable_qids(recs)

    conditions = {}
    for cond in [c for c, rule in cfg["switched"].items() if rule == "all"]:
        rows, excluded = pair_with_h0(recs, cond)
        rows = attach_labels(rows, [k for k in key if k["condition"] == cond], labels)
        ref = condition_metrics(recs, cond, *b)
        conditions[cond] = {
            "n_eligible": len(rows),
            "excluded": excluded,
            "switch": ref["switch"],
            "random_switch": ref["random_switch"],
            **label_metrics(rows, cfg["labels"], *b),
            "stable_questions": label_metrics(
                [r for r in rows if r["qid"] in stable], cfg["labels"], *b
            ),
        }
    metrics = {
        "source_run": f"results/{built['source_run']}",
        "label_sheet": f"results/{label_dir.name}",
        "labels_sha256": hashlib.sha256(label_file.read_bytes()).hexdigest(),
        "keywords_version": built["keywords"]["version"],
        "bootstrap": boot,
        "noise_h0_flip": noise_metrics(recs, *b),
        "conditions": conditions,
    }
    out = REPO_ROOT / "results" / f"{datetime.now():%Y%m%d-%H%M}_label_rates_{args.desc}"
    out.mkdir(parents=True, exist_ok=False)
    (out / "metrics.json").write_text(json.dumps(metrics, indent=2))
    (out / "git_sha.txt").write_text(git)
    (out / "resolved_config.json").write_text(
        json.dumps({"scoring": load_config("scoring"), "labelling": cfg}, indent=2)
    )
    print(json.dumps(metrics, indent=2))
    print(f"\nWritten to {out.relative_to(REPO_ROOT)}. Add a line to docs/RESEARCH_LOG.md.")


if __name__ == "__main__":
    main()
