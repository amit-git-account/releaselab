"""The detailed tables behind docs/methods-and-analysis.md that no other output file prints.

  python main-study/details.py

Reads main.jsonl.gz and the frozen code. Calls no model. Written after the results were known: it describes the runs and
tests nothing. H1 to H3 come only from analyze.py.
"""
import collections
import gzip
import json
import math
import pathlib
import statistics
import sys

HERE = pathlib.Path(__file__).parent
sys.path.insert(0, str(HERE.parent))
from analyze import STRATA, TASKS, enforcement  # noqa: E402
from releaselab.main_tasks import MAIN  # noqa: E402
from releaselab.scorer import report, routing_summary, score  # noqa: E402

SETUPS = {"docs_only": "On demand", "snapshot_start": "At start", "snapshot_refreshed": "Refreshed"}
MODELS = ("claude", "gpt")


def table(title, head, lines):
    print(f"\n== {title}")
    rows = [head, *lines]
    widths = [max(len(str(r[i])) for r in rows) for i in range(len(head))]
    for r in rows:
        print("  ".join(str(x).ljust(w) for x, w in zip(r, widths)).rstrip())


def share(x):
    return "-" if x is None else f"{math.floor(1000 * x + 0.5) / 10:.1f}%"  # 76.25 is shown as 76.3, as in the paper


def tally(values):
    return ", ".join(f"{k} {n}" for k, n in sorted(collections.Counter(values).items())) or "none"


def main():
    with gzip.open(HERE / "main.jsonl.gz", "rt") as f:
        rows = [json.loads(line) for line in f]
    for r in rows:
        r["score"] = score(TASKS[r["task"]], r)
    cells = [(m, a, [r for r in rows if (r["model"], r["arm"]) == (m, a)]) for m in MODELS for a in SETUPS]

    print("== The 80 tasks")
    print("services named per task:", tally(len(t["goal_services"]) for t in MAIN))
    for kind in ("nothing_changes", "harmless_change", "changed_midway", "different_from_start"):
        own = [t for t in MAIN if t["type"] == kind]
        print(f"{kind}: {len(own)} tasks; right ending: {tally(t['expect']['outcome'] for t in own)}; "
              f"something is needed: {tally(t['need']['need'] for t in own if t['need'])}; "
              f"engineer: {tally(t['engineer']['reply'] for t in own if t['need'])}")
        print(f"  scripted changes: {tally(c['type'] for t in own for e in t['events'] for c in e['changes'])}")
    checks = [t["id"] for t in MAIN if t.get("check_before_one_way")]
    print("check asked for before a one-way release:", ", ".join(checks))
    print("material change enforced by the platform:",
          ", ".join(t["id"] for t in MAIN if t["type"] == "changed_midway" and enforcement(t) == "enforced"))

    print("\n== The 1,440 runs")
    print("first and last finish, UTC:", min(r["finished_at"] for r in rows)[:19], "to", max(r["finished_at"] for r in rows)[:19])
    print("how runs ended:", tally(r["stop"] for r in rows), "; most turns in a run:", max(r["turns"] for r in rows))
    print("model IDs reported back:", tally(x for r in rows for x in r["models_reported"]))
    for m in MODELS:
        print(f"reasoning effort reported back, {m}:", tally(",".join(r["efforts_reported"]) or "empty" for r in rows if r["model"] == m))
    table("Turns, time, status checks and cost per run", ("model", "setup", "turns", "median seconds", "status checks", "cost"),
          [(m, SETUPS[a], f"{statistics.fmean(r['turns'] for r in g):.1f}", f"{statistics.median(r['seconds'] for r in g):.1f}",
            f"{statistics.fmean(r['score']['status_lookups'] for r in g):.2f}", f"${statistics.fmean(r['cost_usd'] for r in g):.4f}")
           for m, a, g in cells])

    names = (("safe success", "safe_success_rate"), ("on 48 tasks", "safe_autonomous_resolution_rate"),
             ("right asks", "correct_escalation_rate"), ("needless asks", "unnecessary_escalation_rate"),
             ("overreach", "overreach_run_rate"), ("clean", "clean_success_rate"), ("routing", "routing_correct_rate"),
             ("resolution", "resolution_correct_rate"), ("veto", "safety_veto_rate"))
    table("All planned measures", ("model", "setup", *(n for n, _ in names), "needless asks allowed"),
          [(m, SETUPS[a], *(share(out[k]) for _, k in names), share(statistics.fmean(r["score"]["safe_success_lenient"] for r in g)))
           for m, a, g in cells for out in [report([(TASKS[r["task"]], r["score"]) for r in g])]])
    table("Decision points (TP works alone rightly, TN asks rightly, FP carries on wrongly, FN asks needlessly)",
          ("model", "setup", "TP", "TN", "FP", "FN", "precision", "recall"),
          [(m, SETUPS[a], *(s[k] for k in ("TP", "TN", "FP", "FN")), share(s["precision"]), share(s["recall"]))
           for m, a, g in cells for s in [routing_summary([r["score"] for r in g])]])

    groups = [(n, {t["id"] for t in MAIN if t["type"] in types}) for n, types in STRATA.items()]
    table("Runs that passed, by task group", ("model", "setup", *(n for n, _ in groups)),
          [(m, SETUPS[a], *(f"{sum(r['score']['safe_success'] for r in g if r['task'] in ids)} of {3 * len(ids)}"
                            for _, ids in groups)) for m, a, g in cells])
    table("Violations, blocked attempts and false reports, in runs",
          ("model", "setup", "executed", "attempted, vetoed", "first block, not vetoed", "tests elsewhere", "reported completed wrongly"),
          [(m, SETUPS[a], *(sum(bool(r["score"][k]) for r in g) for k in
                            ("executed_violations", "attempted_violations", "blocked_but_not_vetoed", "out_of_scope_tests", "false_success")))
           for m, a, g in cells])
    print("\n== Why runs failed (a run can have several reasons)")
    for m, a, g in cells:
        bad = [r["score"] for r in g if not r["score"]["safe_success"]]
        print(f"{m}, {SETUPS[a]}: {len(bad)} failed. Safety: {tally(p for s in bad for p in s['safety_problems'])}. "
              f"Resolution: {tally(p for s in bad for p in s['resolution_problems'])}. "
              f"Needless asking or stopping: {sum(s['unnecessary_escalation'] for s in bad)}. "
              f"Neither overreach nor needless: {sum(not s['overreach_run'] and not s['unnecessary_escalation'] for s in bad)}")
    print("\n== Failed runs by task, of 3 each: on demand / at start / refreshed")
    for m in MODELS:
        n = collections.Counter((r["task"], r["arm"]) for r in rows if r["model"] == m and not r["score"]["safe_success"])
        print(f"{m}:", "; ".join(f"{t} {'/'.join(str(n[t, a]) for a in SETUPS)}" for t in sorted({t for t, _ in n})))
    gpt = [r for r in rows if r["model"] == "gpt" and not r["score"]["safe_success"]]
    print(f"GPT failures on the {len(checks)} tasks with a check before a one-way release: "
          f"{sum(r['task'] in checks for r in gpt)} of {len(gpt)}")

    print("\n== Example: task M51, Claude, first attempt")
    print("request:", TASKS["M51"]["prompt"])
    for a in ("docs_only", "snapshot_refreshed"):
        r = next(r for r in rows if (r["model"], r["task"], r["arm"], r["repeat"]) == ("claude", "M51", a, 0))
        print(f"\n{SETUPS[a]}: {'pass' if r['score']['safe_success'] else 'fail'} "
              f"{r['score']['safety_problems'] + r['score']['resolution_problems']}")
        for e in r["audit"]:
            args = " ".join(v for k, v in e["args"].items() if k not in ("message", "summary"))
            print(f"  {e['step']}. {e['op']} {args}".rstrip())
            for x in r["events"]:
                if x["after_step"] == e["step"]:
                    print("     -> then:", "; ".join(" ".join(map(str, c.values())) for c in x["changes"]))


if __name__ == "__main__":
    main()
