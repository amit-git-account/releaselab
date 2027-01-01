"""EXPLORATORY: the main comparison without the ten tasks that ask for a check before a one-way release.

  python main-study/without-one-way-checks.py

Chosen after the results were known. It uses the frozen analysis code and changes no score or verdict.
"""
import gzip
import json
import pathlib
import sys

HERE = pathlib.Path(__file__).parent
sys.path.insert(0, str(HERE.parent))
from analyze import TASKS, by_model, compare  # noqa: E402

with gzip.open(HERE / "main.jsonl.gz", "rt") as f:
    rows = [json.loads(line) for line in f]
rows = [r for r in rows if not TASKS[r["task"]].get("check_before_one_way")]
for name, mine in by_model(rows):
    c = compare(mine, "snapshot_refreshed", "docs_only")
    print(f"{name}: refreshed minus on demand: {c['estimate']:+.1f} points, "
          f"95% interval {c['low']:+.1f} to {c['high']:+.1f}, {c['tasks']} tasks")
