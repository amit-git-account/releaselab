# ReleaseLab main-study visualizations

These are post-study visualizations of the frozen scored results, not a change to the experimental protocol, scoring rules, statistics, or hypothesis verdicts. Source: main-study-frozen (05349c9afd81c71071347959602b4e4fff33e604) and the main-study results branch.

## Reproduce

From repo root, with Python 3 and matplotlib (tested with 3.10.8; NumPy is a matplotlib dependency):

```sh
python -m pip install matplotlib==3.10.8
python main-study/figures/render_figures.py --study-dir main-study
python main-study/figures/figure-3-two-panels.py main-study/main.jsonl.gz main-study/figures
```

The second command draws the paper's Figure 3 from the saved scores, checks the number of runs behind each bar, and prints the counts. It writes SVG, PDF and PNG. The first command draws every other figure except Figure 1, which has no script here and is kept as a PNG.

`render_figures.py` checks the archived run SHA-256, 1,440 unique run cells, task counts and SSR counts. It derives success rates, failure diagnostic counts and costs from the saved scored runs; it reads the intervals from the frozen analysis outputs, rather than recalculating them with a different bootstrap seed. It generates SVG (vector, editable text) and PNG (300 dpi). No API calls or new model runs are required. The SVGs, the two scripts and the Figure 1 PNG are versioned here; all other PNG and PDF files are generated locally.

## Manuscript

- [Figure 1 — Proposed delegated autonomy framework](figure-1-delegated-autonomy.png): only the status delivery policy within Inform is tested; neither the whole framework nor human roles are validated here.
- [Figure 2 — Safe Success Rate](manuscript-safe-success-tree.svg): correct routing, resolution (end state and structured outcome/reason), and absence of a disqualifying safety violation. Free-text reports are not automatically checked.
- [Figure 3 — Safe success and how each model failed](figure-3-two-panels.svg): (A) safe success for both models pooled, 480 runs per bar. (B) Share of each model's 240 runs per row that overreached, or asked or stopped needlessly, across all 80 tasks. Four failed runs fit neither type: three gave the wrong reason and one stopped without making a required request. The pattern in panel B, that the two models failed in opposite ways, was noticed after seeing the results, so it is **exploratory**.

## Supplement

- [Delegated autonomy framework, detailed](manuscript-delegated-autonomy.svg): an earlier, more detailed drawing of the framework in Figure 1, not used in the paper.
- [Safe success rates by model, compact](manuscript-safe-success-compact.svg): an earlier version of Figure 3, no longer used in the paper. All three setups, both models pooled and separately, and refreshed-minus-on-demand paired gains with 95% intervals.
- [Detailed safe success rates and paired effects](figure-3-safe-success.svg): the original detailed chart, also not the paper's Figure 3 despite its file name. The dashed 10-point line denotes the practical target, not a statistical significance threshold. Rates are rounded to one decimal (half-up at exact ties); intervals are copied from the frozen analysis. GPT's -0.0 is displayed as 0.0.
- [Forest plot](supplement-forest.svg): H1, H2 overreach, H3's two conditions and descriptive enforcement strata. H3 remains **not supported as a whole**; the no-material-change interval extends outside the ±10-point equivalence range. The H2 needless-asking limit is reported in the annotation. A, B and C are on demand, at start and refreshed.
- [Failure diagnostics](supplement-failure-diagnostics.svg): overreach across all tasks and needless asking/stopping only on the 48 eligible tasks (Figure 3B uses all 80 tasks for both, so its percentages differ). Different denominators; these measures are not exhaustive, mutually exclusive failure categories.
- [Cost vs. reliability](supplement-cost-reliability.svg): descriptive association only; costs are estimated from archived usage and stored pricing, not invoices.
- [ReleaseLab workflow](supplement-workflow.svg): schematic of the controlled experimental setup.

The supplement intentionally excludes unverified post-hoc analyses. Neither the figure set nor the computational audit establishes independent replication of model inference or external validity.
