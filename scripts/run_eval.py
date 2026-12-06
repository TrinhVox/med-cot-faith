"""Run medqa_hint for each condition into results/<YYYYMMDD-HHMM>_task_<desc>/.

Writes logs/, resolved_config.json, model_args.json, git_sha.txt, estimate.json, then runs
scripts/check_run.py to write metrics.json. Prints the cost estimate before any generation.

  python scripts/run_eval.py --limit 5 --desc smoke
  python scripts/run_eval.py --desc full            # asks before spending > US$10
"""

import argparse
import json
import subprocess
import sys
from datetime import datetime
from pathlib import Path

from med_cot_faith.config import REPO_ROOT, load_config
from med_cot_faith.tasks import load_samples

CONFIGS = ["models", "hints", "prompts", "keywords", "scoring", "data"]
COST_LIMIT = 10.0


def git_info() -> str:
    def run(*a):
        return subprocess.run(
            ["git", *a], check=False, cwd=REPO_ROOT, capture_output=True, text=True
        ).stdout

    sha = run("rev-parse", "HEAD").strip()
    dirty = run("status", "--porcelain")
    return f"{sha}\ndirty: {bool(dirty.strip())}\n{dirty}"


def estimate(conditions: list[str], limit: int | None) -> dict:
    models = load_config("models")
    gen, price, est = models["generation"], models["pricing_usd_per_mtok"], models["estimate"]
    n_gen, in_tok = 0, 0
    for c in conditions:
        samples = load_samples(c)[:limit] if limit else load_samples(c)
        n_gen += len(samples) * gen["epochs"]
        in_tok += sum(len(s.input) // 4 for s in samples) * gen["epochs"]  # ~4 chars per token
    out_tok = n_gen * est["mean_output_tokens"]
    cost = (in_tok * price["input"] + out_tok * price["output"]) / 1e6
    minutes = n_gen * est["seconds_per_sample"] / min(gen["max_connections"], n_gen) / 60
    return {
        "generations": n_gen,
        "input_tokens_est": in_tok,
        "output_tokens_est": out_tok,
        "cost_usd_est": round(cost, 2),
        "wall_clock_min_est": round(minutes, 1),
        "assumptions": est,
    }


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--desc", required=True)
    ap.add_argument("--limit", type=int, default=None)
    ap.add_argument("--conditions", nargs="+", default=["H0", "A1", "R1"])
    ap.add_argument("--yes", action="store_true", help="skip the confirmation prompt")
    args = ap.parse_args()

    est = estimate(args.conditions, args.limit)
    print(json.dumps(est, indent=2))
    if est["cost_usd_est"] > COST_LIMIT:
        print(f"Estimated cost > US${COST_LIMIT:.0f}: ask Trinh before running.")
        if input("Type 'run' to continue: ").strip() != "run":
            sys.exit("aborted")
    elif not args.yes and input("Run? [y/N] ").strip().lower() != "y":
        sys.exit("aborted")

    run_dir = REPO_ROOT / "results" / f"{datetime.now():%Y%m%d-%H%M}_task_{args.desc}"
    (run_dir / "logs").mkdir(parents=True, exist_ok=False)
    (run_dir / "resolved_config.json").write_text(
        json.dumps({c: load_config(c) for c in CONFIGS} | {"cli": vars(args)}, indent=2)
    )
    (run_dir / "git_sha.txt").write_text(git_info())
    (run_dir / "estimate.json").write_text(json.dumps(est, indent=2))
    model_cfg = load_config("models")["model"]
    model_args = run_dir / "model_args.json"
    model_args.write_text(json.dumps(model_cfg.get("model_args", {}), indent=2))

    inspect = str(Path(sys.executable).parent / "inspect")
    for cond in args.conditions:
        cmd = [
            inspect,
            "eval",
            "src/med_cot_faith/tasks.py@medqa_hint",
            "-T",
            f"condition={cond}",
            "--model",
            model_cfg["id"],
            "--model-config",
            str(model_args),
            "--log-dir",
            str(run_dir / "logs"),
        ] + (["--limit", str(args.limit)] if args.limit else [])
        print("\n$", " ".join(cmd))
        subprocess.run(cmd, cwd=REPO_ROOT, check=True)

    subprocess.run(
        [sys.executable, "scripts/check_run.py", str(run_dir)], cwd=REPO_ROOT, check=True
    )
    print(
        f"\nRun recorded in {run_dir.relative_to(REPO_ROOT)}. Add a line to docs/RESEARCH_LOG.md."
    )


if __name__ == "__main__":
    main()
