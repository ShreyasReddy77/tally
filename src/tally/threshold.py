"""The threshold: the lowest receipt score that is auto-approved. Outside the frozen setup, since dev picks it.

Printed by: uv run python -m tally.score dev runs/dev-100.jsonl
"""

THRESHOLD = 1.0  # picked by the written rule on the full dev run (T12)
