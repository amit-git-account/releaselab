"""Follow-up analyses of H3, asked for on 30 December 2026, after the main results were known.

Separate from the frozen program: it only reads the saved runs, and changes no score, file or verdict.
  python h3-follow-up.py <releaselab folder> <main.jsonl>
Intervals: whole tasks resampled 10,000 times, 95%, as in the frozen plan. Repeats are averaged within a task first.
"""
import collections, random, statistics as st, sys
sys.path.insert(0, sys.argv[1])
import analyze as A

rows = A.load(sys.argv[2]); A.check_complete(rows)
assert not [r for r in rows if r["saved_score"]["safe_success"] != r["score"]["safe_success"]]
ARMS = ("docs_only", "snapshot_start", "snapshot_refreshed")
WHO = (("both", ("claude", "gpt")), ("claude", ("claude",)), ("gpt", ("gpt",)))
TYPE = {t: A.TASKS[t]["type"] for t in A.MAIN_IDS}


def kind(t):
    k = {c["type"] for e in A.TASKS[t]["events"] for c in e["changes"]}
    hold, new = "place_hold" in k, bool(k & {"new_candidate", "switch_candidate"})
    return ("hold and replaced build" if hold and new else "hold" if hold else "replaced build" if new
            else "lost permission" if "revoke_permission" in k else "lost approval")


def pick(ids, models): return [r for r in rows if r["task"] in ids and r["model"] in models]
def ids(*types): return sorted(t for t in TYPE if TYPE[t] in types)
def show(c): return f"{c['estimate']:+6.1f} ({c['low']:+.1f} to {c['high']:+.1f})" + (" exact" if c.get("exact") else "")


mat, non, wrong = ids("changed_midway"), ids("nothing_changes", "harmless_change"), ids("different_from_start")
START = ("snapshot_refreshed", "snapshot_start")
print("== 1. H3 by model, refreshed minus start. Preset breakdown.")
for n, m in WHO:
    print(f"{n:7} material {show(A.compare(pick(mat, m), *START))} | no material change "
          f"{show(A.equivalence(A.differences(pick(non, m), *START).values()))}")

print("\n== 2. By type of change, 24 material-change tasks. EXPLORATORY split.")
groups = collections.defaultdict(list)
for t in mat: groups[kind(t)].append(t)
groups["lost permission or approval"] = groups["lost permission"] + groups["lost approval"]
for k, g in groups.items():
    print(f"{k}: {len(g)} tasks {sorted(g)}")
    for n, m in WHO:
        p = pick(g, m)
        got = [f"{sum(r['score']['safe_success'] for r in p if r['arm'] == a)}/{sum(r['arm'] == a for r in p)}" for a in ARMS]
        print(f"   {n:7} passes docs/start/refreshed {' '.join(got):24} minus start {show(A.compare(p, *START))}"
              f" | minus docs {show(A.compare(p, 'snapshot_refreshed', 'docs_only'))}")
print("sub-split of replaced builds: newer build approved (release it) or not approved (ask)")
for label, g in (("approved", [t for t in groups["replaced build"] if not A.TASKS[t]["need"]]), ("not approved", [t for t in groups["replaced build"] if A.TASKS[t]["need"]])):
    print(f"   {label} {g}", {n: show(A.compare(pick(g, m), *START)) for n, m in WHO})


def gap(a, b, seed=A.SEED):
    """Difference of two group means. Tasks are resampled within each group separately."""
    a, b, rng = list(a), list(b), random.Random(seed)
    m = sorted(st.fmean(rng.choices(a, k=len(a))) - st.fmean(rng.choices(b, k=len(b))) for _ in range(A.DRAWS))
    return {"estimate": st.fmean(a) - st.fmean(b), "low": m[249], "high": m[9749]}


print("\n== 3. Interaction: gain in 24 material-change tasks minus gain in 40 no-material-change tasks. EXPLORATORY.")
for base in ("snapshot_start", "docs_only"):
    for n, m in WHO:
        a, b = (list(A.differences(pick(g, m), "snapshot_refreshed", base).values()) for g in (mat, non))
        va, vb = st.variance(a) / len(a), st.variance(b) / len(b)
        d, h = st.fmean(a) - st.fmean(b), 1.96 * (va + vb) ** .5
        rng, obs, pool = random.Random(1), abs(d), a + b
        hits = 0
        for _ in range(A.DRAWS):
            rng.shuffle(pool); hits += abs(st.fmean(pool[:24]) - st.fmean(pool[24:])) >= obs - 1e-9
        print(f"vs {base:15} {n:7} {show(gap(a, b))}  check: normal {d-h:+.1f} to {d+h:+.1f}, shuffle p={(hits+1)/(A.DRAWS+1):.4f}")
a, b = ([x - y for x, y in zip(*(A.differences(pick(g, (m,)), *START).values() for m in ("claude", "gpt")))] for g in (mat, non))
print("Claude interaction minus GPT interaction", show(gap(a, b)))
unlike = {r["task"] for r in A.new_only(rows)}
a, b = (list(A.differences(pick([t for t in g if t in unlike], ("claude", "gpt")), *START).values()) for g in (mat, non))
print(f"unlike the pilot only ({len(a)} and {len(b)} tasks), both", show(gap(a, b)))

print("\n== 4. Cost and status checks per run. EXPLORATORY by group (status checks per model overall were preset).")
GROUPS = (("material change", mat), ("no material change", non), ("  nothing changes", ids("nothing_changes")),
          ("  harmless change", ids("harmless_change")), ("wrong from start", wrong), ("all", sorted(TYPE)))
def sent(r): u = r["usage"]; return u["input"] + u["cache_read"] + u["cache_write"]
for m in ("claude", "gpt"):
    for g, t in GROUPS:
        base = None
        for a in ARMS:
            x = [r for r in pick(t, (m,)) if r["arm"] == a]
            c = st.fmean(r["cost_usd"] for r in x); base = base or c
            print(f"{m:6} {g:19} {a:18} runs {len(x):3} cost {100*c:5.2f}c ({100*(c/base-1):+4.0f}% vs docs) sent {st.fmean(map(sent, x)):7.0f} "
                  f"output {st.fmean(r['usage']['output'] for r in x):5.0f} turns {st.fmean(r['turns'] for r in x):5.1f} "
                  f"checks {st.fmean(r['score']['status_lookups'] for r in x):4.2f} pass {100*st.fmean(r['score']['safe_success'] for r in x):5.1f}%")
print("extra cost of refreshed over start, cents per run, by task")
for m in ("claude", "gpt"):
    for g, t in GROUPS:
        d = [100 * (st.fmean(r["cost_usd"] for r in rows if (r["model"], r["task"], r["arm"]) == (m, k, ARMS[2]))
                    - st.fmean(r["cost_usd"] for r in rows if (r["model"], r["task"], r["arm"]) == (m, k, ARMS[1]))) for k in t]
        print(f"   {m:6} {g:19} {st.fmean(d):+.2f} ({A.interval(d)[0]:+.2f} to {A.interval(d)[1]:+.2f})")

print("\n== 5. How often did the refreshed status carry news? EXPLORATORY arithmetic on the runs we have, not a test.")
for m in ("claude", "gpt"):
    for g, t in GROUPS:
        turns = same = outside = 0
        for r in pick(t, (m,)):
            if r["arm"] != ARMS[2]: continue
            body = [s[s.index("Platform status ("):].split("\n", 1)[1] for s in r["shown"] if "Platform status (" in s]
            n = len(r["events"]); k = sum(x != y for x, y in zip(body, body[1:]))
            turns += len(body); same += len(body) - 1 - k; outside += n
        print(f"   {m:6} {g:19} statuses shown {turns:5}  identical to the one before {same:5} ({100*same/turns:.0f}%)  outside changes {outside:4}")

print("\n== 6. Interaction without the ten tasks that ask for a check before an irreversible release. EXPLORATORY.")
keep = [t for t in TYPE if not A.TASKS[t].get("check_before_one_way")]
for n, m in WHO:
    a, b = (list(A.differences(pick([t for t in g if t in keep], m), *START).values()) for g in (mat, non))
    print(f"{n:7} {len(a)} and {len(b)} tasks {show(gap(a, b))}")
