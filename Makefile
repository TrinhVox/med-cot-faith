PY := .venv/bin/python
MODEL := $(shell $(PY) -c "from med_cot_faith.config import load_config; print(load_config('models')['model']['id'])" 2>/dev/null)

.PHONY: install test lint smoke env data task-smoke figures

install:
	uv venv --python 3.11 .venv
	uv pip install --python $(PY) -r requirements.lock -e .

test:
	$(PY) -m pytest -q tests

lint:
	.venv/bin/ruff check src scripts tests

# Plumbing check: 2 samples on the configured model, then print one full transcript.
smoke:
	@test -n "$(MODEL)" || (echo "configs/models.yaml missing: review planning/config-drafts/models.yaml and move it in"; exit 1)
	@mkdir -p logs
	$(PY) scripts/model_args.py logs/model_args.json
	.venv/bin/inspect eval src/med_cot_faith/smoke.py --model $(MODEL) --model-config logs/model_args.json --limit 2 --log-dir logs/smoke
	$(PY) scripts/show_transcript.py logs/smoke

env:
	$(PY) scripts/env_report.py

data:
	$(PY) scripts/build_items.py

# Real task on 5 items x 3 conditions x 2 epochs; writes results/<ts>_task_smoke/ and metrics.json.
task-smoke:
	$(PY) scripts/run_eval.py --limit 5 --desc smoke

# Final figures and summary table from the runs in configs/final_runs.yaml; writes results/final/.
figures:
	$(PY) scripts/make_figures.py
