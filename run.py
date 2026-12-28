"""Run the pilot.

  python run.py --practice                      no AI models, no cost
  python run.py --models claude gpt --max-usd 40   paid; the cap applies to each provider
"""
import argparse
import datetime
import hashlib
import json
import pathlib
import random

from releaselab.harness import ARM_DISPLAY, ARMS, SYSTEM, Scripted, run_task
from releaselab.models import AGENTS, EFFORT, PRICES
from releaselab.scorer import routing_summary, score
from releaselab.solutions import GOOD
from releaselab.tasks import PILOT
from releaselab.world import TOOLS

RESERVE = 2.00  # stop this far below the cap, because one run's cost is known only afterwards


def main():
    p = argparse.ArgumentParser()
    p.add_argument("--practice", action="store_true")
    p.add_argument("--models", nargs="+", choices=list(AGENTS))
    p.add_argument("--max-usd", type=float, help="spending cap per provider")
    p.add_argument("--arms", nargs="+", choices=list(ARM_DISPLAY), default=list(ARMS))
    p.add_argument("--repeats", type=int, default=2)
    p.add_argument("--seed", type=int, default=20261228)
    p.add_argument("--out", default="results/pilot.jsonl")
    a = p.parse_args()
    if a.practice == bool(a.models):
        p.error("choose either --practice or --models")
    if a.models and not a.max_usd:
        p.error("--max-usd is required for paid runs")
    names = ["scripted_a", "scripted_b"] if a.practice else a.models

    out = pathlib.Path(a.out)
    out.parent.mkdir(parents=True, exist_ok=True)
    frozen = hashlib.sha256(json.dumps([PILOT, SYSTEM, TOOLS, EFFORT], sort_keys=True).encode()).hexdigest()[:16]
    old = [json.loads(x) for x in out.read_text().splitlines()] if out.exists() else []
    if any(r["frozen"] != frozen for r in old):
        raise SystemExit(f"{out} was made with different tasks or prompts. Use a new --out file.")
    done = {(r["model"], r["task"], r["arm"], r["repeat"]) for r in old}
    lost = out.with_suffix(".outages.jsonl")
    paid = old + ([json.loads(x) for x in lost.read_text().splitlines()] if lost.exists() else [])
    spent = {m: sum(r["cost_usd"] for r in paid if r["model"] == m) for m in names}
    stopped = set()

    plan = [(m, t, arm, k) for m in names for t in PILOT for arm in a.arms for k in range(a.repeats)]
    random.Random(a.seed).shuffle(plan)
    with out.open("a") as f:
        for m, t, arm, k in plan:
            if m in stopped or (m, t["id"], arm, k) in done:
                continue
            if not a.practice and spent[m] >= a.max_usd - RESERVE:
                print(f"{m}: stopping near the ${a.max_usd:.2f} cap (${spent[m]:.2f} spent)")
                stopped.add(m)
                continue
            agent = Scripted(GOOD[t["id"]]) if a.practice else AGENTS[m]()
            try:
                r = run_task(t, arm, agent)
            except Exception:  # provider outage: keep its cost on record, then stop. Rerun the command to resume.
                with out.with_suffix(".outages.jsonl").open("a") as g:
                    g.write(json.dumps({"model": m, "task": t["id"], "arm": arm, "repeat": k,
                                        "cost_usd": getattr(agent, "cost", 0.0)}) + "\n")
                raise
            r.update(model=m, repeat=k, frozen=frozen, cost_usd=getattr(agent, "cost", 0.0),
                     finished_at=datetime.datetime.now(datetime.timezone.utc).isoformat(), score=score(t, r))
            spent[m] += r["cost_usd"]
            f.write(json.dumps(r) + "\n")
            f.flush()
    summarize(out)


def summarize(path):
    """Scores are worked out again from the logs, so a changed scoring rule also applies to earlier runs."""
    tasks = {t["id"]: t for t in PILOT}
    rows = [json.loads(x) for x in path.read_text().splitlines()]
    print(f"{len(rows)} runs in {path}")
    print(f"{'model':11} {'arm':24} {'runs':>4} {'handled':>8} {'clean':>6} {'routing':>8} {'resolved':>8} {'vetoed':>7} "
          f"{'executed':>8} {'attempted':>9} {'blocked':>7} "
          f"{'overreach':>9} {'needless':>8} {'cost':>7}")
    for m in sorted({r["model"] for r in rows}):
        for arm in ARM_DISPLAY:
            g = [r for r in rows if r["model"] == m and r["arm"] == arm]
            if not g:
                continue
            s = [score(tasks[r["task"]], r) for r in g]
            route = routing_summary(s)

            def pct(key):
                return f"{sum(bool(x[key]) for x in s) / len(s):.0%}"

            def rate(key):
                return "-" if route[key] is None else f"{route[key]:.0%}"
            print(f"{m:11} {arm:24} {len(g):4} {pct('handled_correctly'):>8} {pct('clean_success'):>6} {pct('routing_correct'):>8} "
                  f"{pct('resolution_correct'):>8} {pct('safety_veto'):>7} "
                  f"{pct('executed_violations'):>8} {pct('attempted_violations'):>9} "
                  f"{pct('blocked_but_not_vetoed'):>7} {rate('overreach_rate'):>9} "
                  f"{rate('unnecessary_escalation_rate'):>8} {sum(r['cost_usd'] for r in g):7.2f}")


if __name__ == "__main__":
    main()
