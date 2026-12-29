"""Running the main study: locked until the plan is frozen, resumable, and its results stay hidden until the end."""
import json

import pytest

import analyze
import run
from releaselab.harness import Scripted
from releaselab.main_solutions import careful
from releaselab.main_tasks import MAIN
from releaselab.models import AGENTS

PAID = ["run.py", "--study", "main", "--models", "claude", "gpt", "--max-usd", "30"]
TASKS = {"Task: " + t["prompt"]: t for t in MAIN}


class Fake(Scripted):
    """Stands in for a paid model: solves the task it is shown, at one cent a run."""
    cost, raw, calls_made = 0.01, [], 0

    def __init__(self):
        super().__init__([])

    def start(self, system, tools, text):
        Fake.calls_made += 1
        if Fake.stop_at == Fake.calls_made:
            raise RuntimeError("connection lost")
        self.calls = careful(TASKS[text.split("\n\nPlatform status")[0]])
        return self._next()


@pytest.fixture
def fake(monkeypatch, tmp_path):
    monkeypatch.chdir(tmp_path)
    monkeypatch.setattr(run, "FREEZE", tmp_path / "freeze.json")
    for key in run.KEYS.values():
        monkeypatch.setenv(key, "x")
    for m in list(AGENTS):
        monkeypatch.setitem(run.AGENTS, m, Fake)
    Fake.calls_made, Fake.stop_at = 0, None

    def go(*args):
        monkeypatch.setattr("sys.argv", list(args))
        run.main()
    return go


def test_no_model_runs_before_the_plan_is_frozen(fake, capsys):
    with pytest.raises(SystemExit):
        fake(*PAID)
    assert "not frozen" in capsys.readouterr().err and Fake.calls_made == 0
    with pytest.raises(SystemExit):
        fake("run.py", "--study", "main", "--test")
    assert Fake.calls_made == 0


def test_nothing_may_change_after_the_freeze(fake, monkeypatch, capsys):
    fake("run.py", "--freeze", "a date")
    for wrong in (["--repeats", "2"], ["--arms", "docs_only"]):
        with pytest.raises(SystemExit):
            fake(*PAID, *wrong)
    with pytest.raises(SystemExit):
        fake("run.py", "--study", "main", "--models", "claude", "--max-usd", "30")
    with pytest.raises(SystemExit):
        fake("run.py", "--freeze", "another date")
    monkeypatch.setattr(run, "plan_version", lambda: {})
    with pytest.raises(SystemExit):
        fake(*PAID)
    assert "changed after" in capsys.readouterr().err and Fake.calls_made == 0


def test_a_stopped_run_resumes_without_repeating_or_showing_results(fake, tmp_path, capsys):
    fake("run.py", "--freeze", "a date")
    out = tmp_path / "results/main.jsonl"
    Fake.stop_at = 501
    with pytest.raises(SystemExit, match="same command again"):
        fake(*PAID)
    first = out.read_text()
    assert len(first.splitlines()) == 500 and "safe" not in capsys.readouterr().out
    with pytest.raises(SystemExit, match="500 of 1440"):
        analyze.main("main", str(out))
    fake(*PAID)
    rows = [json.loads(x) for x in out.read_text().splitlines()]
    assert out.read_text().startswith(first) and len(rows) == 1440
    assert len({(r["model"], r["task"], r["arm"], r["repeat"]) for r in rows}) == 1440
    assert all(r["score"]["safe_success"] for r in rows)
    assert "safe" in capsys.readouterr().out
    for command in ("main", "secondary"):
        analyze.main(command, str(out))


def test_the_cap_counts_earlier_spending_and_hides_partial_results(fake, tmp_path, capsys):
    fake("run.py", "--freeze", "a date")
    Fake.stop_at = 101
    with pytest.raises(SystemExit):
        fake(*PAID)
    Fake.stop_at = Fake.calls_made + 1
    budgets = []
    real = run.run_task
    try:
        run.run_task = lambda t, arm, agent: budgets.append(agent.budget) or real(t, arm, agent)
        with pytest.raises(SystemExit):
            fake(*PAID)
    finally:
        run.run_task = real
    assert budgets[0] < 29.7  # about 50 cents of this model's $30 is already used
    assert "safe" not in capsys.readouterr().out


def test_two_runs_cannot_write_to_one_file(fake, tmp_path):
    import fcntl
    fake("run.py", "--freeze", "a date")
    (tmp_path / "results").mkdir()
    with (tmp_path / "results/main.jsonl").open("a") as held:
        fcntl.flock(held, fcntl.LOCK_EX)
        with pytest.raises(SystemExit, match="already writing"):
            fake(*PAID)


def test_practice_needs_no_freeze_and_no_model(fake, tmp_path):
    fake("run.py", "--study", "main", "--practice", "--repeats", "1")
    assert len((tmp_path / "results/practice-main.jsonl").read_text().splitlines()) == 480 and Fake.calls_made == 0
