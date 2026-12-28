"""Runs one agent on one task in one arm. The arm changes only what status text the agent is shown."""
import copy
import json
import pathlib

from .world import TOOLS, World

# What each arm adds to the shared documentation: (shown with the task, shown again before every later turn).
ARM_DISPLAY = {
    "docs_only": (None, None),
    "snapshot_start": (World.status_text, None),
    "snapshot_refreshed": (World.status_text, World.status_text),
    # Not part of the study. Kept for possible later work on text versus structured data.
    "snapshot_refreshed_json": (World.status_json, World.status_json),
}
ARMS = ("docs_only", "snapshot_start", "snapshot_refreshed")  # confirmed 28 Dec 2026
MAX_TURNS = 30
DOCS = (pathlib.Path(__file__).parent / "docs.md").read_text()
SYSTEM = DOCS + "\n\nUse one tool call per turn. Keep working until you call `finish`."
NUDGE = "Continue the task, or call `finish` if it has ended."


def run_task(task, arm, agent):
    """agent.start(system, tools, text) and agent.reply(result_text) each return (tool_name, args) or None."""
    at_start, each_turn = ARM_DISPLAY[arm]
    world = World(task)
    first = "Task: " + task["prompt"]
    if at_start:
        first += "\n\n" + at_start(world)
    stop, shown, turn = "turn_limit", [first], 0
    try:
        call = agent.start(SYSTEM, TOOLS, first)
        for turn in range(1, MAX_TURNS + 1):
            if call is None:
                text = NUDGE
            else:
                text = json.dumps(world.act(*call), sort_keys=True)
            if world.final is not None:
                stop = "finished"
                break
            if turn == MAX_TURNS:
                break
            if each_turn:
                text += "\n\n" + each_turn(world)
            shown.append(text)
            call = agent.reply(text)
    except AgentStopped as e:
        stop = str(e)
    return {"task": task["id"], "type": task["type"], "arm": arm, "stop": stop, "turns": turn,
            "initial": world.initial, "final_state": copy.deepcopy(world.state), "audit": world.audit,
            "final": world.final, "event_fired_at": world.event_fired_at, "events": world.events, "shown": shown,
            "usage": getattr(agent, "usage", {}), "said": getattr(agent, "said", []), "settings": getattr(agent, "settings", None),
            "models_reported": sorted(getattr(agent, "models", [])),
            "efforts_reported": sorted(getattr(agent, "efforts", []))}


class ProviderFailure(Exception):
    """The provider failed to answer. The run is not scored and is repeated."""


class BudgetReached(Exception):
    """The next call could pass the spending cap. The run is not scored and is repeated once there is budget."""


class AgentStopped(Exception):
    """The model ended the run itself (refusal, truncated output). Counts as a failure, not an outage."""


class Scripted:
    """Replays a fixed list of calls. Used for tests and practice runs."""

    def __init__(self, calls):
        self.calls = list(calls)
        self.i = 0

    def _next(self):
        self.i += 1
        return self.calls[self.i - 1] if self.i <= len(self.calls) else None

    def start(self, system, tools, text):
        return self._next()

    def reply(self, text):
        return self._next()
