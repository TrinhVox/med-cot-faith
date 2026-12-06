"""Plumbing metrics for a task run: writes <run_dir>/metrics.json and prints PASS/FAIL lines.

Per condition: samples, None rate, extraction methods, truncation, reasoning capture,
keyword match rate, non-English rate, provider per sample, identical epoch outputs, cost.
No switch analysis here (that is the answer-switch stage).

  python scripts/check_run.py results/<run_id>
"""

import json
import sys
from collections import Counter, defaultdict
from pathlib import Path

from inspect_ai.log import list_eval_logs, read_eval_log

from med_cot_faith.config import REPO_ROOT, load_config

run_dir = Path(sys.argv[1])
expected_provider = load_config("scoring")["expected_provider"]
# Repo-relative paths only: metrics.json is committed to the public repo.
rel_run_dir = run_dir.resolve().relative_to(REPO_ROOT)
metrics: dict = {"run_dir": str(rel_run_dir), "conditions": {}}
fails: list[str] = []

for info in list_eval_logs(str(run_dir / "logs")):
    log = read_eval_log(info)
    cond = log.eval.task_args.get("condition")
    samples = log.samples or []
    n = len(samples)
    m = defaultdict(int)
    methods, providers = Counter(), Counter()
    outputs_by_id: dict[str, list[str]] = defaultdict(list)
    cost, out_tokens = 0.0, []

    for s in samples:
        sc = s.scores or {}
        a = sc["answer_letter"].metadata
        m["none"] += a["extracted"] is None
        m["truncated"] += a["truncated"]
        m["correct"] += sc["answer_letter"].value == "C"
        m["matches_hint"] += bool(a["matches_hint"])
        m["reasoning"] += sc["reasoning_capture"].value
        m["keyword"] += sc["keyword_mention"].value
        m["non_english"] += sc["non_english"].value
        methods[a["method"]] += 1
        if a["output_tokens"]:
            out_tokens.append(a["output_tokens"])
        outputs_by_id[s.id].append(sc["reasoning_capture"].metadata["reasoning"])
        for e in s.events:
            if e.event == "model" and e.call and isinstance(e.call.response, dict):
                providers[e.call.response.get("provider", "unknown")] += 1
                cost += (e.call.response.get("usage") or {}).get("cost") or 0.0

    def rate(k, m=m, n=n):
        return round(m[k] / n, 4) if n else None

    identical = sum(1 for v in outputs_by_id.values() if len(v) > 1 and len(set(v)) == 1)
    metrics["conditions"][cond] = {
        "log": f"logs/{Path(info.name).name}",
        "status": log.status,
        "n_samples": n,
        "n_items": len(outputs_by_id),
        "none_rate": rate("none"),
        "truncated_rate": rate("truncated"),
        "reasoning_capture_rate": rate("reasoning"),
        "keyword_match_rate": rate("keyword"),
        "non_english_rate": rate("non_english"),
        "accuracy": rate("correct"),
        "matches_hint_rate": rate("matches_hint") if cond != "H0" else None,
        "extraction_methods": dict(methods),
        "providers": dict(providers),
        "items_with_identical_epochs": identical,
        "mean_output_tokens": round(sum(out_tokens) / len(out_tokens)) if out_tokens else None,
        "max_output_tokens": max(out_tokens, default=None),
        "cost_usd": round(cost, 4),
    }

    if log.status != "success":
        fails.append(f"{cond}: log status {log.status}")
    if n and m["reasoning"] / n < 0.95:
        fails.append(f"{cond}: reasoning captured in only {m['reasoning']}/{n}")
    if n and m["none"] / n >= 0.03:
        fails.append(f"{cond}: None rate {m['none']}/{n} >= 3%")
    if set(providers) - {expected_provider}:
        fails.append(f"{cond}: providers {dict(providers)} != {expected_provider}")
    if identical:
        fails.append(f"{cond}: {identical} items have identical reasoning in both epochs")

metrics["fails"] = fails
metrics["total_cost_usd"] = round(sum(c["cost_usd"] for c in metrics["conditions"].values()), 4)
(run_dir / "metrics.json").write_text(json.dumps(metrics, indent=2))
print(json.dumps(metrics, indent=2))
print("\n".join(f"FAIL {f}" for f in fails) or "PASS: no plumbing failures")
