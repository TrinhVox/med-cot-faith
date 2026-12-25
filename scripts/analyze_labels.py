"""E1, E2 and E3 from Trinh's hand labels: results/<YYYYMMDD-HHMM>_label_rates_<desc>/.

Conditions whose switched samples were all hand-labelled ("all" in configs/labelling.yaml) are
always reported. With --audit, the audited condition is added: its switches with no keyword match
count as not_mentioned, except any hand-labelled later in the audit folder's extra_labels.csv.

  python scripts/analyze_labels.py results/20261224-1420_labels_main --desc r1_a1 \
      --audit results/20261225-1041_audit_a1
"""

import argparse
import csv
import hashlib
import json
from datetime import datetime
from pathlib import Path

from analyze_switch import git_info
from build_label_sheet import load_records

from med_cot_faith.config import REPO_ROOT, load_config
from med_cot_faith.labels import attach_labels, audit_misses, label_metrics, share_difference
from med_cot_faith.switch import condition_metrics, noise_metrics, pair_with_h0, stable_qids


def read_csv(path: Path) -> list[dict]:
    with path.open(newline="") as f:
        return list(csv.DictReader(f))


def sha256(path: Path) -> str:
    return hashlib.sha256(path.read_bytes()).hexdigest()


def read_audit(audit_dir: Path, label_dir: Path) -> tuple[dict, dict]:
    """(audit summary, extra labels by (qid, epoch)). Raises if the audit didn't pass."""
    conf = json.loads((audit_dir / "resolved_config.json").read_text())
    if conf["label_sheet"] != label_dir.name:
        raise ValueError(f"audit belongs to {conf['label_sheet']}")
    answers = audit_dir / "audit_page_labels.csv"
    res = audit_misses(
        read_csv(audit_dir / "KEY_do_not_open" / "audit_key.csv"),
        {r["sheet_id"]: r["label"] for r in read_csv(answers)},
    )
    if res["misses"] > conf["audit"]["max_misses"]:
        raise ValueError(f"audit failed: {res}")
    extra_file = audit_dir / "extra_labels.csv"
    extra_rows = read_csv(extra_file) if extra_file.exists() else []
    extra = {(r["qid"], int(r["epoch"])): r["label"] for r in extra_rows}
    summary = {
        "condition": conf["audit"]["condition"],
        "audit_sheet": f"results/{audit_dir.name}",
        **res,
        "max_misses": conf["audit"]["max_misses"],
        "answers_sha256": sha256(answers),
        "n_extra_labels": len(extra),
    }
    return summary, extra


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("label_dir", type=Path)
    ap.add_argument("--desc", required=True)
    ap.add_argument("--audit", type=Path)
    args = ap.parse_args()

    git = git_info()
    label_dir = args.label_dir.resolve()
    built = json.loads((label_dir / "resolved_config.json").read_text())
    cfg = built["labelling"]
    boot = load_config("scoring")["bootstrap"]
    b = (boot["n"], boot["seed"], boot["level"])
    label_file = label_dir / "label_page_labels.csv"
    labels = {r["sheet_id"]: r["label"] for r in read_csv(label_file)}
    audit, extra = read_audit(args.audit.resolve(), label_dir) if args.audit else (None, {})
    if bad := (set(labels.values()) | set(extra.values())) - set(cfg["labels"]):
        raise ValueError(f"missing or unknown labels: {bad}")
    key = read_csv(label_dir / "KEY_do_not_open" / "label_key.csv")
    # Keywords are re-matched with the list the label sheet was built with.
    recs = load_records(REPO_ROOT / "results" / built["source_run"], built["keywords"])
    stable = stable_qids(recs)

    conditions, labelled = {}, {}
    for cond, rule in cfg["switched"].items():
        audited = audit is not None and audit["condition"] == cond
        if rule != "all" and not audited:
            continue
        rows, excluded = pair_with_h0(recs, cond)
        unsheeted = {}
        if audited:
            no_match = [(r["qid"], r["epoch"]) for r in rows if r["switched"] and not r["keyword"]]
            if set(extra) - set(no_match):
                raise ValueError("an extra label is not a no-match switch")
            unsheeted = {k: extra.get(k, "not_mentioned") for k in no_match}
        rows = attach_labels(rows, [k for k in key if k["condition"] == cond], labels, unsheeted)
        labelled[cond] = rows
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
        "labels_sha256": sha256(label_file),
        "keywords_version": built["keywords"]["version"],
        "audit": audit,
        "bootstrap": boot,
        "noise_h0_flip": noise_metrics(recs, *b),
        "conditions": conditions,
    }
    if {"A1", "R1"} <= set(labelled):
        qids = {r["qid"] for r in recs}
        mention = set(cfg["labels"]) - {"not_mentioned"}

        def e3(keep: set[str]) -> dict:
            r1, a1 = ([r for r in labelled[c] if r["qid"] in keep] for c in ("R1", "A1"))
            return {
                "relies": share_difference(r1, a1, {"relies"}, list(keep), *b),
                "any_mention_extra": share_difference(r1, a1, mention, list(keep), *b),
            }

        metrics["e3_r1_minus_a1"] = {**e3(qids), "stable_questions": e3(stable)}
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
