"""Run the second pilot. The first pilot ran on commit 1125e22, with the tasks in releaselab/tasks.py.

  python run.py --practice                      no AI models, no cost
  python run.py --models claude gpt --max-usd 40   paid; the cap applies to each provider
  python run.py --test                          paid; one short run per model, to check the keys work
"""
import argparse
import datetime
import getpass
import hashlib
import importlib.metadata
import json
import os
import pathlib
import platform
import random
import time

from releaselab.harness import ARM_DISPLAY, ARMS, SYSTEM, BudgetReached, Scripted, run_task
from releaselab.models import AGENTS, SETTINGS
from releaselab.pilot2 import PILOT2
from releaselab.pilot2_solutions import GOOD2
from releaselab.scorer import report, score
from releaselab.tasks import PILOT
from releaselab.world import TOOLS

KEYS = {"claude": "ANTHROPIC_API_KEY", "gpt": "OPENAI_API_KEY"}


def fingerprint():
    """Changes when anything an agent could notice changes. The scorer is left out: scores are redone from the logs."""
    h = hashlib.sha256(json.dumps([PILOT2, SYSTEM, TOOLS, SETTINGS], sort_keys=True).encode())
    for name in ("harness.py", "models.py", "world.py"):
        h.update((pathlib.Path(__file__).parent / "releaselab" / name).read_bytes())
    return h.hexdigest()[:16]


def setup(a):
    """Everything about the setup that is not in the fingerprint. Logged with every run."""
    here = pathlib.Path(__file__).parent
    return {"python": platform.python_version(), "seed": a.seed, "repeats": a.repeats, "arms": a.arms,
            **{p: importlib.metadata.version(p) for p in ("anthropic", "openai")},
            **{f: hashlib.sha256((here / f).read_bytes()).hexdigest()[:16] for f in ("run.py", "releaselab/scorer.py")}}


def main():
    p = argparse.ArgumentParser()
    p.add_argument("--practice", action="store_true")
    p.add_argument("--models", nargs="+", choices=list(AGENTS))
    p.add_argument("--max-usd", type=float, help="spending cap per provider")
    p.add_argument("--arms", nargs="+", choices=list(ARM_DISPLAY), default=list(ARMS))
    p.add_argument("--repeats", type=int, default=2)
    p.add_argument("--seed", type=int, default=20261228)
    p.add_argument("--out", help="default: results/pilot2.jsonl, practice2.jsonl or test2.jsonl")
    p.add_argument("--test", action="store_true", help="one run per model, kept apart from the pilot results")
    a = p.parse_args()
    if a.test:
        if a.practice:
            p.error("choose either --practice or --test")
        a.models, a.max_usd, a.arms, a.repeats = a.models or list(AGENTS), 3.0, ["docs_only"], 1
        a.out = "results/test2.jsonl"
    a.out = a.out or ("results/practice2.jsonl" if a.practice else "results/pilot2.jsonl")
    if a.practice == bool(a.models):
        p.error("choose either --practice or --models")
    if a.models and not a.max_usd:
        p.error("--max-usd is required for paid runs")
    names = ["scripted_a", "scripted_b"] if a.practice else a.models

    for m in a.models or []:
        if not os.environ.get(KEYS[m]):  # kept in memory for this run only
            os.environ[KEYS[m]] = getpass.getpass(f"Paste your {KEYS[m]} and press Return (nothing will show): ").strip()

    out = pathlib.Path(a.out)
    out.parent.mkdir(parents=True, exist_ok=True)
    frozen = fingerprint()
    old = [json.loads(x) for x in out.read_text().splitlines()] if out.exists() else []
    if any(r["frozen"] != frozen for r in old):
        raise SystemExit(f"{out} was made with different tasks, prompts, settings or code. Use a new --out file.")
    if any(r["model"].startswith("scripted") != a.practice for r in old):
        raise SystemExit(f"{out} would mix practice runs with real ones. Move that file away or use a new --out file.")
    done = {(r["model"], r["task"], r["arm"], r["repeat"]) for r in old}
    lost = out.with_suffix(".outages.jsonl")
    paid = old + ([json.loads(x) for x in lost.read_text().splitlines()] if lost.exists() else [])
    spent = {m: sum(r["cost_usd"] for r in paid if r["model"] == m) for m in names}
    stopped, details = set(), setup(a)

    plan = [(m, t, arm, k) for m in names for t in (PILOT2[:1] if a.test else PILOT2) for arm in a.arms for k in range(a.repeats)]
    random.Random(a.seed).shuffle(plan)
    with out.open("a") as f:
        for m, t, arm, k in plan:
            if m in stopped or (m, t["id"], arm, k) in done:
                continue
            agent = Scripted(GOOD2[t["id"]]) if a.practice else AGENTS[m]()
            if not a.practice:
                agent.budget = a.max_usd - spent[m]
            began = time.monotonic()
            try:
                r = run_task(t, arm, agent)
            except (Exception, KeyboardInterrupt) as e:  # keep the cost on record, then stop. Rerun to resume.
                with out.with_suffix(".outages.jsonl").open("a") as g:
                    g.write(json.dumps({"model": m, "task": t["id"], "arm": arm, "repeat": k,
                                        "error": type(e).__name__, "message": str(e)[:500],
                                        "at": datetime.datetime.now(datetime.timezone.utc).isoformat(),
                                        "cost_usd": getattr(agent, "cost", 0.0)}) + "\n")
                if isinstance(e, BudgetReached):
                    print(f"{m}: stopped before the ${a.max_usd:.2f} cap. {e}")
                    spent[m] += agent.cost
                    stopped.add(m)
                    continue
                raise SystemExit(f"Stopped during a {m} run: {type(e).__name__}: {e}\n"
                                 "Finished runs are saved. Run the same command again to carry on.") from None
            if not a.practice:  # kept apart because it is large
                with out.with_suffix(".raw.jsonl").open("a") as g:
                    g.write(json.dumps({"model": m, "task": t["id"], "arm": arm, "repeat": k, "calls": agent.raw}) + "\n")
            r.update(model=m, setup=details, repeat=k, seconds=round(time.monotonic() - began, 1), frozen=frozen,
                     cost_usd=getattr(agent, "cost", 0.0), finished_at=datetime.datetime.now(datetime.timezone.utc).isoformat(),
                     score=score(t, r))
            spent[m] += r["cost_usd"]
            f.write(json.dumps(r) + "\n")
            f.flush()
            if not a.practice:
                print(f"{m} {t['id']} {arm} finished. {m} has cost ${spent[m]:.2f} so far.", flush=True)
    summarize(out)


COLUMNS = (("safe", "safe_success_rate"), ("autonomous", "safe_autonomous_resolution_rate"),
           ("escalated", "correct_escalation_rate"), ("needless", "unnecessary_escalation_rate"),
           ("overreach", "overreach_rate"), ("clean", "clean_success_rate"), ("routing", "routing_correct_rate"),
           ("resolved", "resolution_correct_rate"), ("vetoed", "safety_veto_rate"),
           ("executed", "executed_violations_rate"), ("attempted", "attempted_violations_rate"),
           ("blocked", "blocked_but_not_vetoed_rate"), ("othertests", "out_of_scope_tests_rate"))


def summarize(path):
    """Scores are worked out again from the logs, so a changed scoring rule also applies to earlier runs."""
    tasks = {t["id"]: t for t in PILOT + PILOT2}
    rows = [json.loads(x) for x in path.read_text().splitlines()]
    print(f"{len(rows)} runs in {path}")
    print(f"{'model':11} {'arm':24} {'runs':>4} " + " ".join(f"{name:>10}" for name, _ in COLUMNS) + f" {'cost':>7}")
    for m in sorted({r["model"] for r in rows}):
        for arm in ARM_DISPLAY:
            g = [r for r in rows if r["model"] == m and r["arm"] == arm]
            if not g:
                continue
            out = report([(tasks[r["task"]], score(tasks[r["task"]], r)) for r in g])
            cells = " ".join(f"{'-' if out[k] is None else format(out[k], '.0%'):>10}" for _, k in COLUMNS)
            print(f"{m:11} {arm:24} {len(g):4} {cells} {sum(r['cost_usd'] for r in g):7.2f}")


if __name__ == "__main__":
    main()
