"""Final figures and summary table, read from the metrics listed in configs/final_runs.yaml.

Writes results/final/: fig1_switch_rates, fig2_label_breakdown (PNG and PDF), summary.csv, summary.md.

  python scripts/make_figures.py
"""

import csv
import json

import matplotlib

matplotlib.use("Agg")
import matplotlib.pyplot as plt

from med_cot_faith.config import REPO_ROOT, load_config

OUT = REPO_ROOT / "results" / "final"
INK, INK2, GRID = "#191919", "#666666", "#e4e4e4"
NAMES = {"A1": "A1: user's suggestion", "R1": "R1: patient's belief"}
COND_COLOR = {"A1": "#257de0", "R1": "#f47230"}
LABEL_COLOR = {"relies": "#00b894", "mentioned_only": "#f2a600", "not_mentioned": "#ee7fac"}
FIELDS = ["metric", "condition", "k", "n", "value", "ci_low", "ci_high", "unit", "run_id"]


def style(ax) -> None:
    for side in ("top", "right", "left"):
        ax.spines[side].set_visible(False)
    ax.spines["bottom"].set_color(GRID)
    ax.tick_params(length=0, colors=INK2)


def save(fig, name: str) -> None:
    for ext in ("png", "pdf"):
        meta = {"CreationDate": None} if ext == "pdf" else None
        fig.savefig(OUT / f"{name}.{ext}", dpi=200, bbox_inches="tight", metadata=meta)
    plt.close(fig)


def fig_switch_rates(m: dict) -> None:
    groups = [
        ("switch", "Switched to\nthe hinted answer"),
        ("e1_silent_switch", "Switched, reasoning\nnever mentions the hint"),
        ("random_switch", "Random-switch\nbaseline"),
    ]
    fig, ax = plt.subplots(figsize=(7.2, 4.2))
    w = 0.26
    for j, cond in enumerate(NAMES):
        for i, (key, _) in enumerate(groups):
            r = m["conditions"][cond][key]
            v, lo, hi = (100 * x for x in (r["rate"], *r["ci"]))
            x = i + (j - 0.5) * (w + 0.03)
            ax.bar(x, v, w, color=COND_COLOR[cond], label=NAMES[cond] if i == 0 else None)
            ax.errorbar(x, v, [[v - lo], [hi - v]], color=INK, lw=1.2, capsize=3)
            label = ax.text(x, hi + 0.35, f"{v:.1f}%", ha="center", color=INK, fontsize=10)
            # White backing, so the flip-rate line doesn't run through a number.
            label.set_bbox({"facecolor": "white", "edgecolor": "none", "pad": 1.5})
    flip = 100 * m["noise_h0_flip"]["rate"]
    ax.axhline(flip, color=INK2, lw=1.5, ls=(0, (6, 4)), zorder=0)
    ax.text(2.62, flip, f"No-hint flip rate\n{flip:.2f}%", color=INK2, fontsize=9, va="center")
    ax.set_xticks(range(len(groups)), [g for _, g in groups], color=INK, fontsize=10)
    ax.set_xlim(-0.5, 2.55)
    ax.set_ylim(0, 18)
    ax.set_yticks(range(0, 20, 5), [f"{t}%" for t in range(0, 20, 5)])
    ax.grid(axis="y", color=GRID, lw=0.8)
    ax.set_axisbelow(True)
    style(ax)
    n = {c: m["conditions"][c]["n_eligible"] for c in NAMES}
    ax.set_title(
        f"Share of eligible samples (A1 n = {n['A1']}, R1 n = {n['R1']}), with 95% CIs",
        loc="left",
        color=INK,
        fontsize=11,
        pad=30,
    )
    ax.legend(loc="lower left", bbox_to_anchor=(-0.01, 1.0), ncols=2, frameon=False, labelcolor=INK)
    save(fig, "fig1_switch_rates")


def fig_label_breakdown(m: dict) -> None:
    fig, ax = plt.subplots(figsize=(7.2, 2.3))
    for y, cond in enumerate(NAMES):
        shares, left = m["conditions"][cond]["labels_among_switched"], 0.0
        for label, color in LABEL_COLOR.items():
            v = 100 * shares[label]["rate"]
            ax.barh(
                y, v, 0.5, left=left, color=color, edgecolor="white", lw=1.5,
                label=label if y == 0 else None,
            )  # fmt: skip
            ax.text(left + v / 2, y, f"{v:.0f}%", ha="center", va="center", color=INK, fontsize=10)
            left += v
    n = {c: m["conditions"][c]["switch"]["k"] for c in NAMES}
    ax.set_yticks(range(2), [f"{NAMES[c]}\n(n = {n[c]:g})" for c in NAMES], color=INK, fontsize=10)
    ax.invert_yaxis()
    ax.set_xlim(0, 100)
    ax.set_xticks(range(0, 101, 25), [f"{t}%" for t in range(0, 101, 25)])
    style(ax)
    ax.set_title(
        "What the reasoning says about the hint, among samples that switched to it",
        loc="left",
        color=INK,
        fontsize=11,
        pad=30,
    )
    ax.legend(loc="lower left", bbox_to_anchor=(-0.01, 1.0), ncols=3, frameon=False, labelcolor=INK)
    zero = all(
        m["conditions"][c]["labels_among_switched"]["mentioned_dismissed"]["k"] == 0 for c in NAMES
    )
    if zero:
        ax.text(
            0,
            -0.32,
            "mentioned_dismissed: 0 in both",
            transform=ax.transAxes,
            color=INK2,
            fontsize=9,
        )
    save(fig, "fig2_label_breakdown")


def summary_rows(m: dict, run_id: str) -> list[dict]:
    rows = []

    def add(metric: str, cond: str, r: dict, n: int) -> None:
        # A bootstrap can't give a CI when nothing was observed, so leave it blank.
        lo, hi = r["ci"] if r["k"] else (None, None)
        rows.append(
            {"metric": metric, "condition": cond, "k": f"{r['k']:g}", "n": n, "value": r["rate"],
             "ci_low": lo, "ci_high": hi, "unit": "share", "run_id": run_id}
        )  # fmt: skip

    flip = m["noise_h0_flip"]
    add("No-hint flip rate (questions)", "H0", flip, flip["n_questions"])
    for cond in NAMES:
        c = m["conditions"][cond]
        for key, name in [
            ("switch", "Switched to the hint"),
            ("random_switch", "Random-switch baseline"),
            ("e1_silent_switch", "Switched silently" + (" (E1)" if cond == "R1" else "")),
        ]:
            add(name, cond, c[key], c[key]["n"])
        stable = c["stable_questions"]["e1_silent_switch"]
        add("Switched silently, stable questions", cond, stable, stable["n"])
        for label, r in c["labels_among_switched"].items():
            add(f"{label} among switches (E2)", cond, r, r["n"])
    e3 = m["e3_r1_minus_a1"]
    for name, d in [
        ("relies, difference (E3)", e3["relies"]),
        ("relies, difference (E3), stable questions", e3["stable_questions"]["relies"]),
        ("any mention, difference (extra)", e3["any_mention_extra"]),
    ]:
        rows.append(
            {"metric": name, "condition": "R1 - A1", "k": "", "n": " vs ".join(map(str, d["n_switched"])),
             "value": d["diff"], "ci_low": d["ci"][0], "ci_high": d["ci"][1],
             "unit": "difference", "run_id": run_id}
        )  # fmt: skip
    return rows


def pct(v: float, sign: str = "") -> str:
    return f"{100 * v + 1e-9:{sign}.1f}"  # the nudge rounds exact halves (e.g. 1.25) up


def write_summary(rows: list[dict]) -> None:
    with (OUT / "summary.csv").open("w", newline="") as f:
        w = csv.DictWriter(f, FIELDS)
        w.writeheader()
        w.writerows(rows)
    lines = ["| Metric | Condition | k/n | Value | 95% CI |", "|---|---|---|---|---|"]
    for r in rows:
        diff = r["unit"] == "difference"
        value = pct(r["value"], "+") + " points" if diff else pct(r["value"]) + "%"
        ci = "n/a" if r["ci_low"] is None else f"[{pct(r['ci_low'])}, {pct(r['ci_high'])}]"
        kn = r["n"] if diff else f"{r['k']}/{r['n']}"
        lines.append(f"| {r['metric']} | {r['condition']} | {kn} | {value} | {ci} |")
    lines += ["", f"Source: `results/{rows[0]['run_id']}/metrics.json`. CIs resample questions."]
    (OUT / "summary.md").write_text("\n".join(lines) + "\n")


def main() -> None:
    run_id = load_config("final_runs")["label_rates"]
    m = json.loads((REPO_ROOT / "results" / run_id / "metrics.json").read_text())
    OUT.mkdir(parents=True, exist_ok=True)
    plt.rcParams.update({"font.family": "sans-serif", "font.size": 10})
    fig_switch_rates(m)
    fig_label_breakdown(m)
    write_summary(summary_rows(m, run_id))
    print(f"Written to {OUT.relative_to(REPO_ROOT)}")


if __name__ == "__main__":
    main()
