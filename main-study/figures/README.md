# ReleaseLab main-study visualizations

These are post-study visualizations of the frozen scored results, not a change to the experimental protocol, scoring rules, statistics, or hypothesis verdicts. Source: main-study-frozen (05349c9afd81c71071347959602b4e4fff33e604) and the main-study results branch.

## Reproduce

From repo root, with Python 3 and matplotlib (tested with 3.10.8; NumPy is a matplotlib dependency):

```sh
python -m pip install matplotlib==3.10.8
python main-study/figures/render_figures.py --study-dir main-study
```

The script checks the archived run SHA-256, 1,440 unique run cells, task counts and SSR counts. It derives success rates, failure diagnostic counts and costs from the saved scored runs; it reads the intervals from the frozen analysis outputs, rather than recalculating them with a different bootstrap seed. It generates SVG (vector, editable text) and PNG (300 dpi). No API calls or new model runs are required. The PNG files are generated locally; only the SVGs and the generator are versioned here.

## Manuscript

- [Figure 1 — Proposed delegated autonomy framework](manuscript-delegated-autonomy.svg): only the status delivery policy within Inform is tested; neither the whole framework nor human roles are validated here.
- [Figure 2 — Safe Success Rate](manuscript-safe-success-tree.svg): correct routing, resolution (end state and structured outcome/reason), and absence of a disqualifying safety violation. Free-text reports are not automatically checked.
- [Figure 3 — Safe success rates](manuscript-safe-success-compact.svg): all three arms, both models pooled and separately, and refreshed-minus-on-demand paired gains with 95% intervals.

## Supplement

- [Detailed safe success rates and paired effects](figure-3-safe-success.svg): the original two-panel visualization. The dashed 10-point line denotes the practical target, not a statistical significance threshold. Rates are rounded to one decimal (half-up at exact ties); intervals are copied from the frozen analysis. GPT's -0.0 is displayed as 0.0.

- [Forest plot](supplement-forest.svg): H1, H2 overreach, H3's two conditions and descriptive enforcement strata. H3 remains **not supported as a whole**; the no-material-change interval extends outside the ±10-point equivalence range. The H2 needless-asking limit is reported in the annotation. A, B and C are on demand, at start and refreshed.
- [Failure diagnostics](supplement-failure-diagnostics.svg): overreach across all tasks and needless asking/stopping only on the 48 eligible tasks. Different denominators; these measures are not exhaustive, mutually exclusive failure categories.
- [Cost vs. reliability](supplement-cost-reliability.svg): descriptive association only; costs are estimated from archived usage and stored pricing, not invoices.
- [ReleaseLab workflow](supplement-workflow.svg): schematic of the controlled experimental setup.

The supplement intentionally excludes unverified post-hoc analyses. Neither the figure set nor the computational audit establishes independent replication of model inference or external validity.
