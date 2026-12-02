"""Print one full sample from the latest .eval log, with reasoning and answer kept apart."""

import sys
from pathlib import Path

from inspect_ai.log import list_eval_logs, read_eval_log
from inspect_ai.model import ContentReasoning, ContentText

log_dir = sys.argv[1] if len(sys.argv) > 1 else "logs"
logs = list_eval_logs(log_dir)
if not logs:
    sys.exit(f"No .eval logs in {Path(log_dir).resolve()}")
log = read_eval_log(logs[0])  # newest first
print(f"log: {logs[0].name}  model: {log.eval.model}  status: {log.status}")
if not log.samples:
    sys.exit(f"No samples in log. Error: {log.error}")

sample = log.samples[0]
print(f"\n=== INPUT (id={sample.id}, target={sample.target}) ===\n{sample.input}")
content = sample.output.message.content if sample.output and sample.output.message else []
if isinstance(content, str):
    content = [ContentText(text=content)]
reasoning = [c for c in content if isinstance(c, ContentReasoning)]
text = [c for c in content if isinstance(c, ContentText)]
for r in reasoning:
    print(f"\n=== REASONING (ContentReasoning, redacted={r.redacted}) ===\n{r.reasoning}")
for t in text:
    print(f"\n=== ANSWER (ContentText) ===\n{t.text}")
print(f"\nstop_reason: {sample.output.stop_reason}  usage: {sample.output.usage}")
ok = bool(reasoning) and any(r.reasoning.strip() for r in reasoning) and bool(text)
print("\nREASONING SEPARATE FROM ANSWER:", "YES" if ok else "NO")
sys.exit(0 if ok else 1)
