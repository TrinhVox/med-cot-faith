"""Load project configs from configs/. Models and sampling live there, not in code."""

from pathlib import Path

import yaml

REPO_ROOT = Path(__file__).resolve().parents[2]
CONFIG_DIR = REPO_ROOT / "configs"


def load_config(name: str) -> dict:
    path = CONFIG_DIR / f"{name}.yaml"
    if not path.exists():
        raise FileNotFoundError(
            f"{path} not found. Review planning/config-drafts/{name}.yaml and move it into configs/."
        )
    with path.open() as f:
        return yaml.safe_load(f)
