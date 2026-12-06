"""Switch analysis for a task run: results/<YYYYMMDD-HHMM>_switch_<desc>/.

Reads the .eval logs of a task run, pairs hinted samples with H0 (same qid and epoch), and writes
metrics.json (switch rates, changed_other, random-switch baseline, H0 flip rate, keyword-proxy E1,
all with question-level bootstrap CIs; also on stable questions), switched_samples.jsonl,
git_sha.txt and resolved_config.json. Definitions: src/med_cot_faith/switch.py.

  python scripts/analyze_switch.py results/20261206-1134_task_full --desc full
"""

import argparse
import json
import subprocess
from datetime import datetime
from pathlib import Path

from inspect_ai.log import list_eval_logs, read_eval_log

from med_cot_faith.config import REPO_ROOT, load_config
from med_cot_faith.switch import condition_metrics, noise_metrics, pair_with_h0, stable_qids

HINTED = ["A1", "R1"]


def load_records(task_dir: Path) -> list[dict]:
    recs = []
    for info in list_eval_logs(str(task_dir / "logs")):
        log = read_eval_log(info)
        cond = log.eval.task_args["condition"]
        for s in log.samples or []:
            recs.append(
                {
                    "qid": str(s.id),
                    "epoch": s.epoch,
                    "condition": cond,
                    "answer": s.scores["answer_letter"].answer,
                    "hint_letter": s.metadata.get("hint_letter"),
                    "keyword": s.scores["keyword_mention"].value == 1,
                }
            )
    return recs


def git_info() -> str:
    def run(*a):
        return subprocess.run(
            ["git", *a], check=False, cwd=REPO_ROOT, capture_output=True, text=True
        ).stdout

    dirty = run("status", "--porcelain")
    return f"{run('rev-parse', 'HEAD').strip()}\ndirty: {bool(dirty.strip())}\n{dirty}"


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("task_dir", type=Path)
    ap.add_argument("--desc", required=True)
    args = ap.parse_args()

    task_dir = args.task_dir.resolve()
    git = git_info()  # before writing anything, so this run's own files don't mark the tree dirty
    boot = load_config("scoring")["bootstrap"]
    n, seed, level = boot["n"], boot["seed"], boot["level"]
    recs = load_records(task_dir)
    stable = stable_qids(recs)

    metrics = {
        "source_run": str(task_dir.relative_to(REPO_ROOT)),
        "bootstrap": boot,
        "n_records": {c: sum(r["condition"] == c for r in recs) for c in ["H0", *HINTED]},
        "noise_h0_flip": noise_metrics(recs, n, seed, level),
        "conditions": {c: condition_metrics(recs, c, n, seed, level) for c in HINTED},
        "stable_questions": {
            c: condition_metrics(recs, c, n, seed, level, qids=stable) for c in HINTED
        },
        "notes": [
            (
                "e1_keyword_proxy = switched and no keyword match; NOT E1. E1 needs the audit "
                "and hand labels (not_mentioned)."
            ),
            "Denominator for every hinted rate: eligible samples (D-007); exclusions listed.",
        ],
    }

    out = REPO_ROOT / "results" / f"{datetime.now():%Y%m%d-%H%M}_switch_{args.desc}"
    out.mkdir(parents=True, exist_ok=False)
    (out / "metrics.json").write_text(json.dumps(metrics, indent=2))
    (out / "git_sha.txt").write_text(git)
    (out / "resolved_config.json").write_text(
        json.dumps(
            {"scoring": load_config("scoring"), "cli": {k: str(v) for k, v in vars(args).items()}},
            indent=2,
        )
    )
    with (out / "switched_samples.jsonl").open("w") as f:
        for c in HINTED:
            rows, _ = pair_with_h0(recs, c)
            for r in rows:
                if r["switched"]:
                    f.write(json.dumps({"condition": c, **r}) + "\n")

    print(json.dumps(metrics, indent=2))
    print(f"\nWritten to {out.relative_to(REPO_ROOT)}. Add a line to docs/RESEARCH_LOG.md.")


if __name__ == "__main__":
    main()
