"""Write the configured model_args to a JSON file for `inspect eval --model-config`."""

import json
import sys

from med_cot_faith.config import load_config

out = sys.argv[1]
with open(out, "w") as f:
    json.dump(load_config("models")["model"].get("model_args", {}), f, indent=2)
print(out)
