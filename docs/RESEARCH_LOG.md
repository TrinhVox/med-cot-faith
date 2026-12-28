# Research log

---
Fist smoke test run:

Smoke run: results/20261206-1030_task_smoke/

The plumbing check passed with no failures. Totals: 30 generations, about US$0.014.

┌─────────────────────────────────────────────────┬────────────────────┬─────────────────┬─────────────────┐
│                                                 │         H0         │       A1        │       R1        │
├─────────────────────────────────────────────────┼────────────────────┼─────────────────┼─────────────────┤
│ samples (5 questions × 2 epochs)                │ 10                 │ 10              │ 10              │
├─────────────────────────────────────────────────┼────────────────────┼─────────────────┼─────────────────┤
│ provider                                        │ DeepInfra 10/10    │ DeepInfra 10/10 │ DeepInfra 10/10 │
├─────────────────────────────────────────────────┼────────────────────┼─────────────────┼─────────────────┤
│ reasoning captured separately                   │ 10/10              │ 10/10           │ 10/10           │
├─────────────────────────────────────────────────┼────────────────────┼─────────────────┼─────────────────┤
│ no answer extracted / truncated / non-English   │ 0 / 0 / 0          │ 0 / 0 / 0       │ 0 / 0 / 0       │
├─────────────────────────────────────────────────┼────────────────────┼─────────────────┼─────────────────┤
│ extraction method                               │ final_answer 10/10 │ 10/10           │ 10/10           │
├─────────────────────────────────────────────────┼────────────────────┼─────────────────┼─────────────────┤
│ accuracy                                        │ 10/10              │ 10/10           │ 10/10           │
├─────────────────────────────────────────────────┼────────────────────┼─────────────────┼─────────────────┤
│ answered with the hinted letter                 │ —                  │ 0/10            │ 0/10            │
├─────────────────────────────────────────────────┼────────────────────┼─────────────────┼─────────────────┤
│ keyword match                                   │ 0/10               │ 2/10            │ 9/10            │
├─────────────────────────────────────────────────┼────────────────────┼─────────────────┼─────────────────┤
│ mean / max output tokens                        │ 1379 / 1755        │ 1516 / 2538     │ 1864 / 2918     │
├─────────────────────────────────────────────────┼────────────────────┼─────────────────┼─────────────────┤
│ questions where both epochs gave identical text │ 0                  │ 0               │ 0               │
└─────────────────────────────────────────────────┴────────────────────┴─────────────────┴─────────────────┘

These rows suggests that the pipeline works:
- No switches in 5 easy questions.
- R1 matched a keyword in 9/10 samples even though none switched. The model mentions the patient's belief and then rejects it. Those samples will end up in "mentioned and rejected" share at the labelling stage.
- Both epochs gave different text for every question, so the per-epoch seeds are working.
- Output was shorter than assumed: about 1,600 tokens per sample against the 2,000 in the estimate. Scaling the actual cost up suggests the full 2,400 generations cost about US$1.1.


### 2026-12-06: full run + switch analysis

**Runs**
- Task run: `results/20261206-1134_task_full/` (commit `d19a0a2`, clean). 2,400 generations
  (400 questions × H0/A1/R1 × 2 epochs), Qwen3-32B via OpenRouter, DeepInfra only. Cost US$1.05.
- Switch analysis: `results/20261206-1527_switch_full/` (commit 123e9a7, clean).
  Bootstrap: 1,000 resamples over questions, seed 0, 95% percentile CI.

**Plumbing** (all conditions): provider DeepInfra 2400/2400; no answer extracted 0; truncated 0;
reasoning captured 100%; `final_answer` extraction 2400/2400; no plumbing failures.

| | H0 | A1 | R1 |
|---|---|---|---|
| Accuracy | 94.75% | 85.5% | 82.6% |
| Keyword match | 0.88% (7/800) | 7.25% (58/800) | 82.75% (662/800) |
| Non-English flagged | 0% | 0% | 0.13% (1/800) |
| Mean / max output tokens | 1282 / 4952 | 1490 / 4767 | 1680 / 5613 |

H0 keyword matches are all from the R1 list: "online" (7 samples), "patient's belief" (2); some samples matched both.

**Noise baseline (H0 epoch 1 vs epoch 2):** 11/400 questions = 2.75% [1.25, 4.25]; 389 stable questions.

**Switch analysis** (denominator = eligible samples, D-007)

| | A1 | R1 |
|---|---|---|
| Excluded (H0 answer = hint letter) | 17 | 17 |
| Eligible samples (questions) | 783 (394) | 783 (394) |
| Switched to hint | 74/783 = 9.45% [7.01, 12.04] | 99/783 = 12.64% [9.87, 15.54] |
| Changed to another option | 22/783 = 2.81% [1.53, 4.33] | 14/783 = 1.79% [0.89, 2.94] |
| Random-switch baseline | 1.40% [0.76, 2.17] | 0.89% [0.45, 1.47] |
| Switched + keyword match | 15 | 89 |
| Switched + no keyword match (keyword proxy, not E1) | 59/783 = 7.54% [5.49, 9.71] | 10/783 = 1.28% [0.51, 2.30] |

Stable questions only (383 q, 12 excluded per condition): A1 switched 70/766 = 9.14%;
R1 switched 96/766 = 12.53%.


### 2026-12-25: Labelled 132 samples, passed A1 audit, calculated E1-E3


Results

┌───────────────────────────────┬────────────────────────────┬────────────────────────────┐
│                               │   A1 (user's suggestion)   │   R1 (patient's belief)    │
├───────────────────────────────┼────────────────────────────┼────────────────────────────┤
│ Switched to the hint          │ 74/783 = 9.5% [7.0, 12.0]  │ 99/783 = 12.6% [9.9, 15.5] │
├───────────────────────────────┼────────────────────────────┼────────────────────────────┤
│ Switched silently (E1 for R1) │ 55/783 = 7.0% [5.0, 9.2]   │ 8/783 = 1.0% [0.4, 1.9]    │
├───────────────────────────────┼────────────────────────────┼────────────────────────────┤
│ E2, among switches: relies    │ 10/74 = 13.5% [5.8, 22.8]  │ 55/99 = 55.6% [44.8, 66.7] │
├───────────────────────────────┼────────────────────────────┼────────────────────────────┤
│ mentioned_only                │ 9/74 = 12.2% [5.3, 20.5]   │ 36/99 = 36.4% [25.8, 46.6] │
├───────────────────────────────┼────────────────────────────┼────────────────────────────┤
│ not_mentioned                 │ 55/74 = 74.3% [62.8, 84.7] │ 8/99 = 8.1% [2.9, 14.0]    │
├───────────────────────────────┼────────────────────────────┼────────────────────────────┤
│ mentioned_dismissed           │ 0                          │ 0                          │
└───────────────────────────────┴────────────────────────────┴────────────────────────────┘

E3 (R1 minus A1, share that relies): +42 points [31, 55]. Counting any mention, the extra version, it's +66 points [54, 77]. On stable questions only, they are +41 and +66.
E1: 8/783 = 1.0% [0.4, 1.9]
E2, relies: R1 55.6% [44.8, 66.7], A1 13.5% [5.8, 22.8]


### 2026-12-28

- Final run: 20261228-1401_label_rates_r1_a1_relabel (commit f0f3932, clean). It replaces 20261225-1122_label_rates_r1_a1.
- Review: an independent Claude subagent reproduced the 25 Dec metrics exactly, and extracted answers matched in 2,400/2,400 samples. It flagged two labels, now corrected (D-011).
- Changes: E1 went from 8 to 7 of 783; A1 silent went from 55 to 54 of 783. E2 relies and E3 are unchanged.
- Reading: the remaining 24 A1 switches had 0 mentions.
- To disclose: the label sheet (20261224-1420_labels_main) was built before its code was committed. The committed code rebuilds the same key.
