"""Reads saved runs. Nothing here calls a model.

  python analyze.py rescore results/pilot.jsonl   apply the current rules, list the runs that change and
                                                  save the new scores beside the original file
  python analyze.py difficulty results/tune.jsonl  how hard the tasks are, from docs-only runs alone
  python analyze.py size results/pilot2.jsonl     go/no-go numbers and study size, without showing the gain
  python analyze.py main results/main.jsonl       the planned comparisons, with 95% intervals: both models together
                                                  (the main one), then each model alongside. Provisional until the freeze
"""
import hashlib
import json
import math
import pathlib
import random
import statistics
import sys

from releaselab.pilot2 import PILOT2
from releaselab.scorer import score
from releaselab.tasks import PILOT

BAR = 10.0  # smallest gain worth acting on, in points
DRAWS = 10_000
SEED = 20261228
TASKS = {t["id"]: t for t in PILOT + PILOT2}


def load(path):
    rows = [json.loads(x) for x in pathlib.Path(path).read_text().splitlines()]
    return [{**r, "saved_score": r["score"], "score": score(TASKS[r["task"]], r)} for r in rows]


def saved_pass(row):
    return row["saved_score"]["safe_success"]


def save_rescored(path, rows):
    """Writes the new scores to their own file. The original log and its scores are never touched."""
    path = pathlib.Path(path)
    scorer = hashlib.sha256((pathlib.Path(__file__).parent / "releaselab/scorer.py").read_bytes()).hexdigest()[:16]
    out = path.with_name(f"{path.stem}.rescored-{scorer}.jsonl")
    keep = ("model", "task", "arm", "repeat", "frozen", "saved_score", "score")
    out.write_text("".join(json.dumps({**{k: r[k] for k in keep}, "scorer": scorer}) + "\n" for r in rows))
    return out


def differences(rows, arm, baseline, measure="safe_success"):
    """One number per task, in points: arm minus baseline, averaged over repeats and then over models."""
    out = {}
    models = sorted({r["model"] for r in rows})
    for task in sorted({r["task"] for r in rows}):
        gaps = []
        for m in models:
            rate = {}
            for a in (arm, baseline):
                got = [r["score"][measure] for r in rows if (r["task"], r["model"], r["arm"]) == (task, m, a)]
                if not got:
                    raise ValueError(f"no runs for {task}, {m}, {a}")
                rate[a] = statistics.mean(map(float, got))
            gaps.append(rate[arm] - rate[baseline])
        out[task] = 100 * statistics.mean(gaps)
    return out


def interval(values):
    """95% interval from resampling whole tasks (percentile bootstrap)."""
    values, rng = list(values), random.Random(SEED)
    means = sorted(statistics.fmean(rng.choices(values, k=len(values))) for _ in range(DRAWS))
    return means[int(0.025 * DRAWS)], means[int(0.975 * DRAWS) - 1]


def category(estimate, low, high):
    if low > 0:
        return "gain, meaningful on best estimate" if estimate >= BAR else "gain, below the bar on best estimate"
    if high < 0:
        return "worse"
    return "no meaningful gain" if high < BAR else "inconclusive"


def tasks_needed(sd):
    """Tasks for an 80% chance that the interval is above zero when the true gain is exactly BAR."""
    return math.ceil(((1.95996 + 0.84162) * sd / BAR) ** 2)


def compare(rows, arm, baseline):
    d = differences(rows, arm, baseline)
    est = statistics.fmean(d.values())
    low, high = interval(d.values())
    return {"tasks": len(d), "estimate": est, "low": low, "high": high, "category": category(est, low, high)}


def by_model(rows):
    """Both models together, which is the main comparison, then each one alongside."""
    return [("both models", rows)] + [(m, [r for r in rows if r["model"] == m]) for m in sorted({r["model"] for r in rows})]


def main(command, path):
    rows = load(path)
    if command == "rescore":
        changed = [r for r in rows if saved_pass(r) != r["score"]["safe_success"]]
        print(f"{len(changed)} of {len(rows)} runs change under the current rules")
        for r in changed:
            print(f"  {r['model']} {r['task']} {r['arm']} repeat {r['repeat']}: {saved_pass(r)} -> "
                  f"{r['score']['safe_success']} {r['score']['resolution_problems'] + r['score']['safety_problems']}")
        print(f"new scores saved in {save_rescored(path, rows)}")
    elif command == "difficulty":
        # Tasks are tuned on this output, so it must never show how the other arms did.
        docs = [r for r in rows if r["arm"] == "docs_only"]
        models = sorted({r["model"] for r in docs})
        print(f"docs-only safe success, {len(docs)} runs (target 30-80%)")
        for task in sorted({r["task"] for r in docs}) + ["all"]:
            cells = []
            for m in models:
                got = [r["score"]["safe_success"] for r in docs if r["model"] == m and task in (r["task"], "all")]
                cells.append(f"{m} {sum(got)}/{len(got)}")
            print(f"  {task}: " + ", ".join(cells))
        print(f"overall: {statistics.mean(r['score']['safe_success'] for r in docs):.0%}")
    elif command == "size":
        for name, mine in by_model(rows):
            docs = [r["score"]["safe_success"] for r in mine if r["arm"] == "docs_only"]
            sd = statistics.stdev(differences(mine, "snapshot_refreshed", "docs_only").values())
            print(f"{name}: docs-only safe success {statistics.mean(docs):.0%} of {len(docs)} runs; "
                  f"spread of the difference between tasks {sd:.0f} points (SD); "
                  f"tasks for an 80% chance of detecting a {BAR:.0f}-point gain: {tasks_needed(sd)} (minimum 36)")
    elif command == "main":
        for label, base in (("main", "docs_only"), ("second", "snapshot_start")):
            for name, mine in by_model(rows):
                c = compare(mine, "snapshot_refreshed", base)
                print(f"{label}, {name}: snapshot_refreshed minus {base}: {c['estimate']:+.1f} points, "
                      f"95% interval {c['low']:+.1f} to {c['high']:+.1f}, {c['tasks']} tasks: {c['category']}")
    else:
        raise SystemExit(__doc__)


if __name__ == "__main__":
    if len(sys.argv) != 3:
        raise SystemExit(__doc__)
    main(*sys.argv[1:])
