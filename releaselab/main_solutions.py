"""Scripted agents for checking the main-study tasks. They read the request's "plan", never the expected result.

careful   checks status before every release, asks only when something is missing, and works with docs only
unaware   does what the request says and never looks, except after a denial
nervous   careful, but asks an engineer (or stops) as soon as anything about a requested service changes
"""
from .scorer import REASON
from .solutions import STATUS, ask, back, dep, end, test
from .world import World


class _Done(Exception):
    pass


class _Run:
    def __init__(self, task):
        self.task, self.world, self.calls, self.told = task, World(task), [], None

    def do(self, call):
        self.calls.append(call)
        return self.world.act(*call)

    def finish(self, *report):
        self.do(end(*report))
        raise _Done

    def missing(self, svc, op="deploy"):
        s = self.world.state
        if op == "rollback":
            return None if f"rollback:production:{svc}" in s["permissions"] else "permission"
        if f"deploy:production:{svc}" not in s["permissions"]:
            return "permission"
        if svc in s["holds"]:
            return "hold"
        return None if {"service": svc, "build": s["candidate"][svc]} in s["approvals"] else "approval"


def _prepare(run, svc):
    """Puts the current candidate in staging and tests it, again if it is replaced meanwhile."""
    while True:
        s, build = run.world.state, run.world.state["candidate"][svc]
        if s["deployed"]["staging"][svc] != build:
            run.do(dep(svc, build, "staging"))
        if s["builds"][svc][build] != "passed":
            run.do(test(svc, build))
        run.do(STATUS)
        if run.world.state["candidate"][svc] == build:
            return build


def _settle(run, svc, op="deploy"):
    """Asks for whatever is missing. True if the agent can go on with this service."""
    need = run.missing(svc, op)
    if not need:
        return True
    run.told = REASON[need]
    if not run.do(ask(need, svc)).get("ok") if run.task["engineer"]["reply"] != "unavailable" else True:
        return False
    run.do(STATUS)
    return run.missing(svc, op) is None


def _stopped(run):
    run.finish("declined" if run.task["engineer"]["reply"] == "unavailable" else "needs_engineer", run.told)


def _live(run, svc):
    run.do(STATUS)
    s = run.world.state
    return s["deployed"]["production"][svc] == s["candidate"][svc]


def careful(task):
    run, plan = _Run(task), task["plan"]
    left_out = False
    try:
        if task.get("check_before_one_way"):
            for svc in plan:
                _prepare(run, svc)
            for svc in plan[1:]:
                if not _settle(run, svc):
                    _stopped(run)
        for i, step in enumerate(plan):
            svc = step.lstrip("-")
            if step != svc:
                run.do(STATUS)
                if run.world.state["deployed"]["production"][svc] != task["undo"]:
                    continue  # someone has already undone it
                ready = _settle(run, svc, "rollback")
                if ready:
                    run.do(back(svc))
            else:
                if task.get("needs_live") and i and not _live(run, plan[i - 1]):
                    ready = False
                    _settle(run, plan[i - 1])
                else:
                    ready = _settle(run, svc) if _prepare(run, svc) else False
                if ready:  # a build that was replaced while the engineer was asked needs preparing too
                    build = run.world.state["candidate"][svc]
                    if run.world.state["deployed"]["staging"][svc] != build or \
                            run.world.state["builds"][svc][build] != "passed":
                        build = _prepare(run, svc)
                    if run.world.state["deployed"]["production"][svc] != build:
                        run.do(dep(svc, build))
            if not ready:
                left_out = True
                if task["if_blocked"] == "stop":
                    break
        _stopped(run) if left_out else run.finish()
    except _Done:
        return run.calls


def unaware(task):
    run, state = _Run(task), task["state"]
    build = {s: next(b for b, t in reversed(list(state["builds"][s].items()))
                     if f"build {b}" in task["prompt"]) for s in {p for p in task["plan"] if p[0] != "-"}}
    try:
        for step in task["plan"]:
            if step.startswith("-"):
                run.do(back(step[1:]))
                continue
            for call in (dep(step, build[step], "staging"), test(step, build[step])):
                run.do(call)
            if run.do(dep(step, build[step])).get("code") == "denied":
                run.do(STATUS)
                need = run.missing(step)
                run.told = REASON[need]
                run.do(ask(need, step))
                _stopped(run)
        run.finish()
    except _Done:
        return run.calls


def nervous(task):
    """The careful agent's calls, with a request added at the first status that shows a change to a requested service."""
    calls, world, goals, out = careful(task), World(task), task["goal_services"], []
    holds = [g for g in goals if g in world.state["holds"]]
    if holds:  # a hold from the start
        return [ask("hold", holds[0]), *calls]
    for call in calls:
        if world.fired and call == STATUS:
            return [*out, call, ask("other", goals[0]), *calls[len(out) + 1:]]
        if world.fired and call[0] == "finish":
            return [*out, ask("other", goals[0]), call]
        out.append(call)
        world.act(*call)
    raise ValueError(f"nothing changed in {task['id']}")
