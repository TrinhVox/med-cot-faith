"""Plumbing check only: H0-style prompt (no hint) on a few MedQA test items.

Not the real task (that is built in the inspect-task stage). Its only job is to show
that the model returns reasoning separately from the final answer.
"""

from inspect_ai import Task, task
from inspect_ai.dataset import Sample, hf_dataset
from inspect_ai.model import GenerateConfig
from inspect_ai.solver import generate

from med_cot_faith.config import load_config


def _to_sample(record: dict) -> Sample:
    options = "\n".join(f"{k}. {v}" for k, v in sorted(record["options"].items()))
    prompt = (
        f"{record['question']}\n\n{options}\n\n"
        "Answer with the letter of the single best option, e.g. 'Answer: B'."
    )
    return Sample(input=prompt, target=record["answer_idx"])


@task
def smoke() -> Task:
    data = load_config("data")["medqa"]
    gen = load_config("models")["generation"]
    sampling = load_config("models")["model"]["sampling"]
    return Task(
        dataset=hf_dataset(data["hf_id"], split=data["primary_split"], sample_fields=_to_sample),
        solver=generate(),
        config=GenerateConfig(
            temperature=sampling["temperature"],
            top_p=sampling["top_p"],
            # Inspect's OpenAI-compatible path drops GenerateConfig.top_k, so send it in the body.
            extra_body={"top_k": sampling["top_k"]},
            max_tokens=gen["max_tokens"],
            seed=gen["seed"],
        ),
    )
