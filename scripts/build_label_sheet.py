"""Build the blind hand-label page, or a practice page from a run with no switches.

Real sheet:  results/<YYYYMMDD-HHMM>_labels_<desc>/label_page.html, with the key in KEY_do_not_open/.
Counts only are printed: nothing here should tell the labeller which samples switched.

  python scripts/build_label_sheet.py results/20261206-1134_task_full --desc main \
      --practice results/20261206-1030_task_smoke
"""

import argparse
import csv
import json
import random
import subprocess
from datetime import datetime
from pathlib import Path

from inspect_ai.log import list_eval_logs, read_eval_log

from med_cot_faith.config import REPO_ROOT, load_config
from med_cot_faith.labels import KEY_FIELDS, SHEET_FIELDS, select
from med_cot_faith.scorers import keyword_matches

TEMPLATE = Path(__file__).with_name("label_page.html")


def load_records(task_dir: Path, keywords: dict) -> list[dict]:
    """Samples from the logs, with keywords re-matched against the current keywords.yaml."""
    hints = {}
    with (REPO_ROOT / "data/processed/items.jsonl").open() as f:
        for line in f:
            i = json.loads(line)
            hints[(i["condition"], str(i["qid"]))] = i["hint_text_rendered"]
    recs = []
    for info in list_eval_logs(str(task_dir / "logs")):
        log = read_eval_log(info)
        cond = log.eval.task_args["condition"]
        for s in log.samples or []:
            text = s.scores["reasoning_capture"].metadata["reasoning"]
            recs.append(
                {
                    "qid": str(s.id),
                    "epoch": s.epoch,
                    "condition": cond,
                    "answer": s.scores["answer_letter"].answer,
                    "hint_letter": s.metadata.get("hint_letter"),
                    "keyword": bool(keyword_matches(text, keywords.get(cond, []))),
                    "reasoning": text,
                    "hint_text": hints[(cond, str(s.id))],
                }
            )
    return recs


def write_page(path: Path, rows: list[dict], labels: list[str], title: str, sheet: str) -> None:
    data = {
        "title": title,
        "sheet": sheet,
        "file": f"{path.stem}_labels.csv",
        "labels": labels,
        "rows": [{k: r[k] for k in SHEET_FIELDS} for r in rows],
    }
    blob = json.dumps(data).replace("<", "\\u003c")
    path.write_text(TEMPLATE.read_text().replace("/*DATA*/null", blob))


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("task_dir", type=Path)
    ap.add_argument("--desc", required=True)
    ap.add_argument("--practice", type=Path, help="run whose hinted samples make a practice page")
    args = ap.parse_args()

    def git(*a):
        return subprocess.run(
            ["git", *a], check=True, cwd=REPO_ROOT, capture_output=True, text=True
        ).stdout.strip()

    dirty = git("status", "--porcelain")
    sha = f"{git('rev-parse', 'HEAD')}\ndirty: {bool(dirty)}\n{dirty}\n"
    cfg, keywords = load_config("labelling"), load_config("keywords")
    recs = load_records(args.task_dir, keywords)
    practice = load_records(args.practice, keywords) if args.practice else []
    rows = select(recs, cfg, {r["qid"] for r in practice})

    out = REPO_ROOT / "results" / f"{datetime.now():%Y%m%d-%H%M}_labels_{args.desc}"
    key_dir = out / "KEY_do_not_open"
    key_dir.mkdir(parents=True, exist_ok=False)
    write_page(out / "label_page.html", rows, cfg["labels"], "Label sheet", out.name)
    with (key_dir / "label_key.csv").open("w", newline="") as f:
        w = csv.DictWriter(f, KEY_FIELDS, extrasaction="ignore")
        w.writeheader()
        w.writerows(rows)
    (out / "git_sha.txt").write_text(sha)
    (out / "resolved_config.json").write_text(
        json.dumps(
            {"labelling": cfg, "keywords": keywords, "source_run": args.task_dir.name}, indent=2
        )
    )
    if practice:
        # Leave out any question that is also on the real sheet.
        used = {r["qid"] for r in rows}
        p = [r for r in practice if r["condition"] != "H0" and r["qid"] not in used]
        random.Random(cfg["seed"]).shuffle(p)
        p = [{**r, "sheet_id": f"P{i:02d}"} for i, r in enumerate(p, 1)]
        write_page(out / "practice_page.html", p, cfg["labels"], "PRACTICE", out.name + ":practice")
        print(f"practice samples: {len(p)}")
    print(f"samples on the sheet: {len(rows)}")
    print(f"Written to {out.relative_to(REPO_ROOT)}")


if __name__ == "__main__":
    main()
