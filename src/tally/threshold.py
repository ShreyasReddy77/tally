"""The threshold: the lowest receipt score that is auto-approved. Outside the frozen setup, since dev picks it.

Printed by: uv run python -m tally.score dev runs/dev-30.jsonl
"""

THRESHOLD = 1.0  # shortcut: fixed for the pilot, pick it by the written rule after the full dev run (#4)
