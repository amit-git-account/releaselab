"""The added analysis: exact limits when nothing differs, needless asking, and the comparison between the models."""
import analyze
from releaselab.main_tasks import MAIN


def rows(fails=(), asks=()):
    """fails, asks: (model, arm, task) where the run fails or asks needlessly."""
    out = []
    for m in ("claude", "gpt"):
        for arm in ("docs_only", "snapshot_start", "snapshot_refreshed"):
            for t in MAIN:
                key = (m, arm, t["id"])
                out.append({"model": m, "arm": arm, "task": t["id"], "type": t["type"],
                            "score": {"safe_success": key not in fails and key not in asks, "unnecessary_escalation": key in asks,
                                      "overreach": key in fails, "status_lookups": 1}})
    return out


def test_no_difference_is_not_reported_as_certainty():
    c = analyze.compare(rows(), "snapshot_refreshed", "docs_only")
    assert c["exact"] and c["estimate"] == 0 and 4 < c["high"] == -c["low"] < 5  # 80 tasks: 4.5
    assert round(analyze.upper_limit(0, 36), 1) == 9.7 and round(analyze.upper_limit(0, 48), 1) == 7.4


def test_needless_asking_uses_only_tasks_that_never_need_an_engineer():
    never = [t["id"] for t in MAIN if not t["need"]]
    assert analyze.needless_asking(rows()) == {**analyze.needless_asking(rows()), "tasks": 48, "more": 0, "ruled_out": True}
    n = analyze.needless_asking(rows(asks={("claude", "snapshot_refreshed", i) for i in never[:3]}))
    assert n["more"] == 3 and not n["ruled_out"]
    assert analyze.needless_asking(rows(asks={("claude", "docs_only", never[0])}))["more"] == 0


def test_model_gap_is_the_difference_between_the_two_gains():
    hard = [t["id"] for t in MAIN if t["type"] == "changed_midway"][:20]
    only_claude = {("claude", "docs_only", i) for i in hard}
    g = analyze.model_gap(rows(only_claude))
    assert g["estimate"] == 25 and g["low"] > 0
    both = analyze.model_gap(rows(only_claude | {("gpt", "docs_only", i) for i in hard}))
    assert both["estimate"] == 0 and both["exact"]
