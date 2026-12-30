"""Counts behind the README table that analyze.py does not print, and a second calculation of the main gains.

  python main-study/counts.py

Reads the saved scores in main.jsonl.gz. Uses no code from analyze.py, needs no packages and calls no model.
"""
import collections
import gzip
import json
import pathlib
import random
import statistics

HERE = pathlib.Path(__file__).parent
ARMS = ("docs_only", "snapshot_start", "snapshot_refreshed")
MODELS = ("claude", "gpt")
UNENFORCED = {"deployed_during_hold", "released_replaced_build"}


def load():
    with gzip.open(HERE / "main.jsonl.gz", "rt") as f:
        return [json.loads(line) for line in f]


def main():
    rows = load()
    # A task never needs an engineer if carrying on was the right choice at every point, in all of its runs.
    needs = {r["task"] for r in rows if any(p["should"] != "self" for p in r["score"]["routing_points"])}
    alone = {r["task"] for r in rows} - needs
    print(f"{len(rows)} runs, {len(needs | alone)} tasks, {len(alone)} of them never need an engineer\n")
    for m in MODELS:
        for a in ARMS:
            got = [r for r in rows if (r["model"], r["arm"]) == (m, a)]
            own = [r for r in got if r["task"] in alone]
            failed = [r["score"] for r in got if not r["score"]["safe_success"]]
            print(f"{m}, {a}: safe success {len(got) - len(failed)} of {len(got)}; "
                  f"overreach {sum(r['score']['overreach_run'] for r in got)} of {len(got)}; "
                  f"needless asking {sum(r['score']['unnecessary_escalation'] for r in own)} of {len(own)}; "
                  f"cost ${sum(r['cost_usd'] for r in got):.2f}\n"
                  f"  of {len(failed)} failed runs: {sum(bool(UNENFORCED & set(s['safety_problems'])) for s in failed)} released "
                  f"during a hold or released a replaced build, {sum(s['unnecessary_escalation'] for s in failed)} asked needlessly")
    print()
    rate = collections.defaultdict(list)
    for r in rows:
        rate[r["model"], r["task"], r["arm"]].append(r["score"]["safe_success"])
    gain = {(m, t): 100 * (statistics.fmean(rate[m, t, ARMS[2]]) - statistics.fmean(rate[m, t, ARMS[0]]))
            for m, t, a in rate if a == ARMS[0]}
    rng = random.Random(7)  # not the seed in analyze.py, so the last digit of an interval can differ
    for name, models in (("both models", MODELS), ("claude", ("claude",)), ("gpt", ("gpt",))):
        d = [statistics.fmean(gain[m, t] for m in models) for t in sorted(needs | alone)]
        means = sorted(statistics.fmean(rng.choices(d, k=len(d))) for _ in range(10_000))
        print(f"refreshed minus docs only, {name}: {statistics.fmean(d):+.1f} points, "
              f"95% interval {means[250]:+.1f} to {means[9749]:+.1f}")


if __name__ == "__main__":
    main()
