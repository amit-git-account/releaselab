"""Reads saved runs. Nothing here calls a model.

  python analyze.py rescore results/pilot.jsonl   apply the current rules, list the runs that change and
                                                  save the new scores beside the original file
  python analyze.py difficulty results/tune.jsonl  how hard the tasks are, from docs-only runs alone
  python analyze.py size results/pilot2.jsonl     go/no-go numbers and study size, without showing the gain
  python analyze.py main results/main.jsonl       the planned comparisons, with 95% intervals: both models together
                                                  (the main one), then each model alongside. Provisional until the freeze
  python analyze.py secondary results/main.jsonl  H2, H3, whether the gain differs between the models, status checks,
                                                  and the main comparison by situation and on new situations only
"""
import collections
import hashlib
import json
import math
import pathlib
import random
import statistics
import sys

from releaselab.main_tasks import MAIN
from releaselab.pilot2 import PILOT2
from releaselab.scorer import score
from releaselab.situations import situation
from releaselab.tasks import PILOT

BAR = 10.0  # smallest gain worth acting on, in points
DRAWS = 10_000
SEED = 20261228
TASKS = {t["id"]: t for t in PILOT + PILOT2 + MAIN}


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


def upper_limit(k, n):
    """Exact upper end of the two-sided 95% interval for a share, k of n (Clopper-Pearson), in points."""
    low, high = k / n, 1.0
    for _ in range(60):
        p = (low + high) / 2
        if sum(math.comb(n, i) * p**i * (1 - p) ** (n - i) for i in range(k + 1)) > 0.025:
            low = p
        else:
            high = p
    return 100 * high


def summary(values):
    """Resampling identical values always gives the same answer, so with no differing task the limits are exact ones."""
    values = list(values)
    est = statistics.fmean(values)
    if any(values):
        low, high = interval(values)
    else:
        high = upper_limit(0, len(values))
        low = -high
    return {"tasks": len(values), "estimate": est, "low": low, "high": high, "exact": not any(values)}


def compare(rows, arm, baseline):
    c = summary(differences(rows, arm, baseline).values())
    return {**c, "category": category(c["estimate"], c["low"], c["high"])}


def by_situation(rows, arm="snapshot_refreshed", baseline="docs_only"):
    """Check on the main comparison: resamples whole groups of loosely matching tasks, in case they behave alike."""
    d, groups = differences(rows, arm, baseline), collections.defaultdict(list)
    for t, v in d.items():
        groups[situation(TASKS[t], "loose")].append(v)
    groups, rng, means = list(groups.values()), random.Random(SEED), []
    for _ in range(DRAWS):
        got = [v for g in rng.choices(groups, k=len(groups)) for v in g]
        means.append(statistics.fmean(got))
    means.sort()
    return {"tasks": len(d), "groups": len(groups), "estimate": statistics.fmean(d.values()),
            "low": means[int(0.025 * DRAWS)], "high": means[int(0.975 * DRAWS) - 1]}


def new_only(rows):
    """Runs on tasks that do not even loosely match a pilot task."""
    seen = {situation(t, "loose") for t in PILOT2}
    return [r for r in rows if situation(TASKS[r["task"]], "loose") not in seen]


def model_gap(rows, one="claude", other="gpt", arm="snapshot_refreshed", baseline="docs_only"):
    """How much larger the gain is for one model than for the other, paired by task. Two models cannot show why."""
    a, b = (differences([r for r in rows if r["model"] == m], arm, baseline) for m in (one, other))
    return summary(a[t] - b[t] for t in a)


def needless_asking(rows, arm="snapshot_refreshed", baseline="docs_only"):
    """H2: of the tasks that never need an engineer, on how many does the agent ask needlessly more often in this arm?"""
    rows = [r for r in rows if not TASKS[r["task"]].get("need")]
    d = differences(rows, arm, baseline, "unnecessary_escalation")
    more = sum(v > 0 for v in d.values())
    high = upper_limit(more, len(d))
    return {"tasks": len(d), "more": more, "high": high, "ruled_out": high < BAR}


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
                      f"95% interval {c['low']:+.1f} to {c['high']:+.1f}, {c['tasks']} tasks: {c['category']}"
                      + (" (no task differs; exact limits)" if c["exact"] else ""))
    elif command == "secondary":
        def show(label, c):
            print(f"{label}: {c['estimate']:+.1f} points, 95% interval {c['low']:+.1f} to {c['high']:+.1f}, {c['tasks']} tasks")
        for name, mine in by_model(rows):
            n = needless_asking(mine)
            print(f"H2, {name}: more needless asking on {n['more']} of {n['tasks']} tasks, true share at most {n['high']:.1f}%: "
                  f"a rise of {BAR:.0f} points or more is {'ruled out' if n['ruled_out'] else 'NOT ruled out'}")
            d = differences(mine, "snapshot_refreshed", "docs_only", "overreach")
            show(f"H2, {name}, overreach, refreshed minus docs only", summary(d.values()))
        for label, types in (("a change matters", ("changed_midway",)), ("no change or a harmless one", ("nothing_changes", "harmless_change"))):
            for name, mine in by_model([r for r in rows if r["type"] in types]):
                show(f"H3, {label}, {name}, refreshed minus start", compare(mine, "snapshot_refreshed", "snapshot_start"))
        show("gain for Claude minus gain for GPT", model_gap(rows))
        for name, mine in by_model(rows):
            c = by_situation(mine)
            show(f"main comparison resampled by {c['groups']} situations, {name}", c)
            if (new := new_only(mine)):
                show(f"main comparison, only situations unlike the pilot, {name}", compare(new, "snapshot_refreshed", "docs_only"))
        for m in sorted({r["model"] for r in rows}):
            for arm in ("docs_only", "snapshot_start", "snapshot_refreshed"):
                got = [r["score"]["status_lookups"] for r in rows if (r["model"], r["arm"]) == (m, arm)]
                print(f"status checks per run, {m}, {arm}: {statistics.fmean(got):.1f}")
    else:
        raise SystemExit(__doc__)


if __name__ == "__main__":
    if len(sys.argv) != 3:
        raise SystemExit(__doc__)
    main(*sys.argv[1:])
