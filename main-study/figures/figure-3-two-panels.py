"""Figure 3 (two panels), drawn from the saved runs.
   python figure-3-two-panels.py main.jsonl.gz OUTDIR
   A: safe success, both models pooled. B: how each model failed."""
import gzip, json, math, pathlib, sys
import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt

rows = [json.loads(x) for x in gzip.open(sys.argv[1], "rt")]
out = pathlib.Path(sys.argv[2])
ARMS = {"docs_only": "On demand", "snapshot_start": "At start", "snapshot_refreshed": "Refreshed"}
INK, SOFT, OVER, ASK, OK = "#191919", "#555555", "#b3400f", "#86b6ef", "#6b6b6b"
plt.rcParams.update({"font.family": "sans-serif", "font.sans-serif": ["Arial", "Helvetica", "Liberation Sans"],
                     "font.size": 7.5, "pdf.fonttype": 42, "svg.fonttype": "none",
                     "svg.hashsalt": "releaselab-main-study-frozen"})
pct = lambda n, d: "100%" if n == d else "0%" if n == 0 else f"{math.floor(1000 * n / d + 0.5) / 10:.1f}%"
scores = lambda arm, models=("claude", "gpt"): [r["score"] for r in rows if r["arm"] == arm and r["model"] in models]

LEFT, RIGHT = -30.3, 36.2
fig, (a, b) = plt.subplots(2, 1, figsize=(3.5, 3.95), height_ratios=[4.6, 10.9])
fig.subplots_adjust(left=0, right=1, top=0.995, bottom=0.01, hspace=0.04)

a.text(LEFT, 0, "A", weight="bold", color=INK, va="center")
a.text(LEFT + 3, 0, "Safe success, both models", color=INK, va="center")
start, scale = -11.5, 0.395  # bars start after the labels; 100% is 39.5 units long
for y, (arm, label) in enumerate(ARMS.items(), 1):
    s = scores(arm); ok = sum(x["safe_success"] for x in s); assert len(s) == 480
    a.text(LEFT, y, label, va="center", color=INK)
    a.barh(y, 100 * ok / 480 * scale, left=start, height=0.66, color=OK)
    a.text(start + 100 * ok / 480 * scale + 0.7, y, pct(ok, 480), va="center", color=INK)
    print("A", arm, ok)
a.plot([start, start], [0.5, 3.5], color="#8a8a8a", lw=0.8)
a.set_ylim(4.0, -0.6)

b.text(LEFT, -2.1, "B", weight="bold", color=INK, va="center")
b.text(LEFT + 3, -2.1, "How each model failed", color=INK, va="center")
b.text(-1, -0.15, "Asked or stopped\nneedlessly", ha="right", va="bottom", color=INK, linespacing=1.1)
b.text(1, -0.15, "Acted too freely\n(overreach)", ha="left", va="bottom", color=INK, linespacing=1.1)
b.text(RIGHT, -0.15, "Safe\nsuccess", ha="center", va="bottom", color=INK, linespacing=1.1)
y = 0.55
for model, name in (("claude", "Claude"), ("gpt", "GPT")):
    b.text(LEFT, y, name, weight="bold", color=INK, va="center")
    for arm, label in ARMS.items():
        y += 1
        s = scores(arm, (model,))
        over, ask, ok = (sum(x[k] for x in s) for k in ("overreach_run", "unnecessary_escalation", "safe_success"))
        assert len(s) == 240 and not any(x["overreach_run"] + x["unnecessary_escalation"] + x["safe_success"] > 1 for x in s)
        print("B", model, arm, "asked", ask, "overreach", over, "safe", ok, "other", 240 - over - ask - ok)
        b.barh(y, over / 2.4, height=0.66, color=OVER)
        b.barh(y, -ask / 2.4, height=0.66, color=ASK)
        b.text(over / 2.4 + 0.7, y, pct(over, 240), va="center", color=INK if over else SOFT)
        b.text(-ask / 2.4 - 0.7, y, pct(ask, 240), va="center", ha="right", color=INK if ask else SOFT)
        b.text(LEFT, y, label, va="center", color=INK)
        b.text(RIGHT, y, pct(ok, 240), va="center", ha="center", color=INK)
    y += 1.35
b.plot([0, 0], [0.1, y - 0.85], color="#8a8a8a", lw=0.8)
b.set_ylim(y - 0.7, -2.7)
for ax in (a, b):
    ax.set_xlim(-31, 40); ax.axis("off")
for ext, date in (("png", {}), ("pdf", {"CreationDate": None}), ("svg", {"Date": None})):  # no dates, so reruns match
    fig.savefig(out / f"figure-3-two-panels.{ext}", dpi=400, metadata=date)
