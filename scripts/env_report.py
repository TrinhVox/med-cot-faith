"""Write results/env.json: library versions, serving provider and git SHA."""

import json
import platform
import subprocess
from importlib.metadata import PackageNotFoundError, version

from med_cot_faith.config import REPO_ROOT, load_config


def _version(pkg: str) -> str | None:
    try:
        return version(pkg)
    except PackageNotFoundError:
        return None


def _git_sha() -> str:
    def git(*args: str) -> str:
        return subprocess.run(
            ["git", *args], cwd=REPO_ROOT, capture_output=True, text=True, check=True
        ).stdout.strip()

    return git("rev-parse", "HEAD") + ("-dirty" if git("status", "--porcelain") else "")


report = {
    "python": platform.python_version(),
    "platform": platform.platform(),
    "inspect_ai": _version("inspect-ai"),
    "openai": _version("openai"),
    "vllm": _version("vllm"),
    "torch": _version("torch"),
    "gpu": None,  # local GPU only if torch + CUDA are present
    "model": load_config("models")["model"]["id"],
    "provider": "openrouter",
    "git_sha": _git_sha(),
}
if report["torch"]:
    import torch

    report["gpu"] = torch.cuda.get_device_name(0) if torch.cuda.is_available() else None

out = REPO_ROOT / "results" / "env.json"
out.parent.mkdir(exist_ok=True)
out.write_text(json.dumps(report, indent=2) + "\n")
print(json.dumps(report, indent=2))
