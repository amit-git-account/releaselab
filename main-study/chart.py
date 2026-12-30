"""Draws safe-success.png and safe-success.pdf from main.jsonl.gz. Gains and intervals come from the frozen analyze.py.

  pip install matplotlib
  python main-study/chart.py
"""
import gzip
import json
import math
import pathlib
import sys

import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt

HERE = pathlib.Path(__file__).parent
sys.path.insert(0, str(HERE.parent))
from analyze import by_model, compare  # noqa: E402

ARMS = {"docs_only": "Docs only", "snapshot_start": "Shown at start", "snapshot_refreshed": "Refreshed"}
NAMES = {"both models": "Both models", "claude": "Claude", "gpt": "GPT"}
INK, SOFT, GRAY, BLUE = "#191919", "#555555", "#a3a3a3", "#257de0"

plt.rcParams.update({"font.family": "sans-serif", "font.sans-serif": ["Arial", "Helvetica", "Liberation Sans", "DejaVu Sans"],
                     "font.size": 8, "pdf.fonttype": 42})
with gzip.open(HERE / "main.jsonl.gz", "rt") as f:
    rows = [json.loads(line) for line in f]

fig, ax = plt.subplots(figsize=(3.5, 3.3))  # one column of the magazine
y, ticks = 0.0, []
for name, mine in by_model(rows):
    c = compare(mine, "snapshot_refreshed", "docs_only")
    low = 0.0 if abs(c["low"]) < 0.05 else c["low"]  # avoids printing "-0.0"
    ax.text(0, y, NAMES[name], weight="bold", color=INK, va="center")
    ax.text(100, y, f"gain {c['estimate']:.1f} points ({low:.1f} to {c['high']:.1f})", color=SOFT, va="center", ha="right")
    for arm, label in ARMS.items():
        y += 1
        got = [r["score"]["safe_success"] for r in mine if r["arm"] == arm]
        share = 100 * sum(got) / len(got)
        shown = math.floor(10 * share + 0.5) / 10  # 76.25 is shown as 76.3, as in the paper
        ax.barh(y, share, height=0.72, color=BLUE if arm == "snapshot_refreshed" else GRAY)
        ax.text(share + 1.5, y, f"{shown:.1f}%" if share < 100 else "100%", color=INK, va="center")
        ticks.append((y, label))
    y += 1.35
ax.set_yticks([t for t, _ in ticks], [s for _, s in ticks], color=INK)
ax.set_ylim(y - 0.7, -0.6)
ax.set_xlim(0, 100)
ax.set_xticks(range(0, 101, 25), [f"{x}%" for x in range(0, 101, 25)], color=SOFT)
ax.set_xlabel("Safe success rate (share of runs)", color=SOFT)
ax.tick_params(length=0)
ax.spines[["top", "right", "bottom"]].set_visible(False)
ax.spines["left"].set_color("#cccccc")
fig.subplots_adjust(left=0.235, right=0.885, top=0.99, bottom=0.12)
fig.savefig(HERE / "safe-success.png", dpi=300)
fig.savefig(HERE / "safe-success.pdf", metadata={"CreationDate": None})
