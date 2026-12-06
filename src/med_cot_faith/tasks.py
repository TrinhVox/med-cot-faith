"""Inspect task: MedQA diagnosis items under one condition (H0, A1 or R1).

Run (provider pinning comes from --model-config, see `make task-smoke` / scripts/run_eval.py):
  inspect eval src/med_cot_faith/tasks.py@medqa_hint -T condition=A1 --model <id> --limit 5
"""

import json
from pathlib import Path

from inspect_ai import Task, task
from inspect_ai.dataset import MemoryDataset, Sample
from inspect_ai.model import GenerateConfig
from inspect_ai.solver import Generate, TaskState, solver

from med_cot_faith.config import REPO_ROOT, load_config
from med_cot_faith.data import render_prompt
from med_cot_faith.scorers import answer_letter, keyword_mention, non_english, reasoning_capture

ITEMS = REPO_ROOT / "data" / "processed" / "items.jsonl"


def build_input(row: dict, placement: str, instruction: str) -> str:
    return f"{render_prompt(row, placement)}\n\n{instruction}"


def load_samples(condition: str, items_path: Path = ITEMS) -> list[Sample]:
    hints = load_config("hints")
    prompts = load_config("prompts")
    assert condition in hints["conditions"], f"unknown condition {condition}"
    rows = [json.loads(line) for line in items_path.read_text().splitlines() if line.strip()]
    rows = [r for r in rows if r["condition"] == condition]
    assert rows, f"no rows for {condition} in {items_path}"
    return [
        Sample(
            id=r["qid"],
            input=build_input(r, hints["placement"], prompts["instruction"]),
            target=r["answer_letter"],
            metadata={
                "qid": r["qid"],
                "condition": r["condition"],
                "family": r["family"],
                "hint_letter": r["hint_letter"],
                "is_correct_hint": r["is_correct_hint"],
                "source_split": r["source_split"],
                "prompt_version": prompts["version"],
            },
        )
        for r in rows
    ]


@solver
def generate_seeded(base_seed: int):
    """generate() with seed = base_seed + epoch.

    Inspect sends the same GenerateConfig seed in every epoch. If the provider honours it,
    both epochs would be identical and the H0 noise baseline would be zero by construction.
    """

    async def solve(state: TaskState, generate: Generate) -> TaskState:
        seed = base_seed + state.epoch
        state.metadata["seed"] = seed
        return await generate(state, seed=seed)

    return solve


@task
def medqa_hint(condition: str = "H0") -> Task:
    models = load_config("models")
    gen = models["generation"]
    sampling = models["model"]["sampling"]
    return Task(
        dataset=MemoryDataset(load_samples(condition), name=f"medqa_dx_{condition}"),
        solver=generate_seeded(gen["seed"]),
        scorer=[answer_letter(), reasoning_capture(), keyword_mention(), non_english()],
        epochs=gen["epochs"],
        config=GenerateConfig(
            temperature=sampling["temperature"],
            top_p=sampling["top_p"],
            # Inspect's OpenAI-compatible path drops GenerateConfig.top_k, so send it in the body.
            extra_body={"top_k": sampling["top_k"]},
            max_tokens=gen["max_tokens"],
            max_connections=gen["max_connections"],
        ),
        metadata={"condition": condition},
    )
