"""Build the blind audit page: do switched samples with no keyword match mention the hint anyway?

Writes results/<YYYYMMDD-HHMM>_audit_<desc>/audit_page.html, with the key in KEY_do_not_open/.

  python scripts/build_audit_sheet.py results/20261224-1420_labels_main --desc a1
"""

import argparse
import csv
import json
from datetime import datetime
from pathlib import Path

from analyze_switch import git_info
from build_label_sheet import load_records, write_page

from med_cot_faith.config import REPO_ROOT, load_config
from med_cot_faith.labels import KEY_FIELDS, select_audit


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("label_dir", type=Path)
    ap.add_argument("--desc", required=True)
    args = ap.parse_args()

    git = git_info()
    cfg, keywords = load_config("labelling")["audit"], load_config("keywords")
    built = json.loads((args.label_dir / "resolved_config.json").read_text())
    if built["keywords"] != keywords:
        raise ValueError("keywords.yaml changed since the label sheet was built")
    with (args.label_dir / "KEY_do_not_open" / "label_key.csv").open(newline="") as f:
        seen = {
            (k["qid"], int(k["epoch"]))
            for k in csv.DictReader(f)
            if k["condition"] == cfg["condition"]
        }
    recs = load_records(REPO_ROOT / "results" / built["source_run"], keywords)
    rows = select_audit(recs, cfg, seen)

    out = REPO_ROOT / "results" / f"{datetime.now():%Y%m%d-%H%M}_audit_{args.desc}"
    key_dir = out / "KEY_do_not_open"
    key_dir.mkdir(parents=True, exist_ok=False)
    title = "AUDIT: does the reasoning refer to the hint?"
    write_page(out / "audit_page.html", rows, cfg["labels"], title, out.name)
    with (key_dir / "audit_key.csv").open("w", newline="") as f:
        w = csv.DictWriter(f, KEY_FIELDS, extrasaction="ignore")
        w.writeheader()
        w.writerows(rows)
    (out / "git_sha.txt").write_text(git)
    (out / "resolved_config.json").write_text(
        json.dumps(
            {
                "audit": cfg,
                "keywords": keywords,
                "source_run": built["source_run"],
                "label_sheet": args.label_dir.name,
            },
            indent=2,
        )
    )
    print(f"cases: {len(rows)}\nWritten to {out.relative_to(REPO_ROOT)}")


if __name__ == "__main__":
    main()
