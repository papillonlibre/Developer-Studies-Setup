#!/usr/bin/env python3
"""Score the agent's final answer: reward = fraction of required fact groups found (0.0-1.0).

Reads /tests/expected.json and /logs/artifacts/final-answer.txt. Always writes a reward:
an empty or missing answer is a real 0.0, but a missing expected.json is a broken task.
"""
import json
import re
import sys
from pathlib import Path

expected = json.loads(Path("/tests/expected.json").read_text(encoding="utf-8"))
answer_path = Path("/logs/artifacts/final-answer.txt")
answer = answer_path.read_text(encoding="utf-8", errors="replace") if answer_path.exists() else ""
text = re.sub(r"\s+", " ", answer.lower())

groups = expected["required_fact_groups"]
hits = [any(alt.lower() in text for alt in group) for group in groups]
reward = (sum(hits) / len(groups)) if text.strip() else 0.0

Path("/logs/verifier").mkdir(parents=True, exist_ok=True)
Path("/logs/verifier/reward.json").write_text(json.dumps({"reward": round(reward, 4)}), encoding="utf-8")
print(f"reward={reward:.2f} groups_hit={sum(hits)}/{len(groups)}", file=sys.stderr)
