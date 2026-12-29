"""Claude and GPT adapters. Both keep the full, unedited history and allow one tool call per turn."""
import json
import time

from .harness import AgentStopped, BudgetReached, ProviderFailure

# USD per million tokens, checked 28 Dec 2026. Recheck before a paid run.
PRICES = {
    "claude-sonnet-5-6": {"input": 2.00, "cache_read": 0.10, "cache_write": 2.50, "output": 10.00},
    "gpt-6.2-sol": {"input": 2.00, "cache_read": 0.10, "cache_write": 2.50, "output": 10.00},
}
MAX_OUTPUT = 16000
EFFORT = "medium"
# The exact model ID and reasoning setting of each agent. Every run logs these, plus what the provider reports back.
SETTINGS = {
    "claude": {"model_id": "claude-sonnet-5-6", "reasoning": {"thinking": "adaptive", "effort": EFFORT},
               "max_output_tokens": MAX_OUTPUT},
    "gpt": {"model_id": "gpt-6.2-sol", "reasoning": {"effort": EFFORT}, "max_output_tokens": MAX_OUTPUT},
}


class WrongModel(Exception):
    """The provider answered with a different model or reasoning setting. Stops the study instead of mixing results."""


class _Base:
    def __init__(self, client):
        self.settings = SETTINGS[self.name]
        self.model, self.client = self.settings["model_id"], client
        self.usage = {"input": 0, "cache_read": 0, "cache_write": 0, "output": 0}
        self.models, self.efforts = set(), set()
        self.budget = None  # USD left for this provider, set by the runner
        self.raw = []  # every reply as received, with its time
        self.said = []  # what the model wrote next to its tool call, one entry per turn

    def _call(self, create, **request):
        # The most the next call could cost: everything sent so far, uncached, plus a full-length answer.
        price = PRICES[self.model]
        size = len(json.dumps(request, default=str)) / 2  # characters per token is well above 2 for this text
        worst = (size * price["cache_write"] + MAX_OUTPUT * price["output"]) / 1e6
        if self.budget is not None and self.cost + worst > self.budget:
            raise BudgetReached(f"${self.cost:.2f} spent in this run, and the next call could cost up to ${worst:.2f}")
        began = time.monotonic()
        r = create(**request)
        self.raw.append({"seconds": round(time.monotonic() - began, 2),
                         "reply": r.model_dump(mode="json") if hasattr(r, "model_dump") else None})
        return r

    def _check(self, model, effort=None):
        self.models.add(model)
        if effort is not None:
            self.efforts.add(effort)
        # A dated snapshot of the requested model is fine.
        if not (model == self.model or model.startswith(self.model + "-20")) or effort not in (None, EFFORT):
            raise WrongModel(f"asked for {self.model} at {EFFORT} effort, got {model} at {effort}")

    @property
    def cost(self):
        return sum(self.usage[k] * PRICES[self.model][k] for k in self.usage) / 1e6


class ClaudeAgent(_Base):
    name = "claude"

    def __init__(self, client=None):
        if client is None:
            import anthropic
            client = anthropic.Anthropic(max_retries=8)
        super().__init__(client)

    def start(self, system, tools, text):
        self.system = system
        self.tools = [{"name": t["name"], "description": t["description"], "input_schema": t["schema"], "strict": True}
                      for t in tools]
        self.messages = [{"role": "user", "content": text}]
        return self._ask()

    def reply(self, text):
        if self.pending:
            content = [{"type": "tool_result", "tool_use_id": self.pending, "content": text}]
        else:
            content = text
        self.messages.append({"role": "user", "content": content})
        return self._ask()

    def _ask(self):
        # No fallback model: a silent switch would mix two models in one result.
        r = self._call(
            self.client.messages.create,
            model=self.model, max_tokens=MAX_OUTPUT, system=self.system, tools=self.tools, messages=self.messages,
            tool_choice={"type": "auto", "disable_parallel_tool_use": True},
            thinking={"type": "adaptive"}, output_config={"effort": EFFORT}, cache_control={"type": "ephemeral"})
        u = r.usage
        self.usage["input"] += u.input_tokens
        self.usage["cache_read"] += u.cache_read_input_tokens or 0
        self.usage["cache_write"] += u.cache_creation_input_tokens or 0
        self.usage["output"] += u.output_tokens
        self._check(r.model)  # the Claude API does not report the effort level back
        self.said.append("\n".join(b.text for b in r.content if b.type == "text"))
        if r.stop_reason not in ("tool_use", "end_turn"):
            raise AgentStopped(r.stop_reason)
        self.messages.append({"role": "assistant", "content": r.content})
        call = next((b for b in r.content if b.type == "tool_use"), None)
        self.pending = call.id if call else None
        return (call.name, call.input) if call else None


class GPTAgent(_Base):
    name = "gpt"

    def __init__(self, client=None):
        if client is None:
            import openai
            client = openai.OpenAI(max_retries=8)
        super().__init__(client)

    def start(self, system, tools, text):
        self.system = system
        self.tools = [{"type": "function", "name": t["name"], "description": t["description"],
                       "parameters": t["schema"], "strict": True} for t in tools]
        self.items = [{"role": "user", "content": text}]
        return self._ask()

    def reply(self, text):
        if self.pending:
            self.items.append({"type": "function_call_output", "call_id": self.pending, "output": text})
        else:
            self.items.append({"role": "user", "content": text})
        return self._ask()

    def _ask(self):
        r = self._call(
            self.client.responses.create,
            model=self.model, instructions=self.system, input=self.items, tools=self.tools, store=False,
            parallel_tool_calls=False, max_output_tokens=MAX_OUTPUT, reasoning={"effort": EFFORT})
        u, d = r.usage, r.usage.input_tokens_details
        read, write = d.cached_tokens or 0, getattr(d, "cache_write_tokens", 0) or 0
        self.usage["input"] += u.input_tokens - read - write
        self.usage["cache_read"] += read
        self.usage["cache_write"] += write
        self.usage["output"] += u.output_tokens
        self._check(r.model, r.reasoning.effort if r.reasoning else None)
        self.said.append("\n".join(c.text for i in r.output if i.type == "message" for c in i.content
                                   if c.type == "output_text"))
        if r.status not in ("completed", "incomplete"):
            raise ProviderFailure(f"{r.status}: {r.error}")
        if r.status == "incomplete":  # cut off by the output limit or a content filter
            raise AgentStopped(f"incomplete: {r.incomplete_details.reason if r.incomplete_details else 'unknown'}")
        self.items.extend(item.to_dict() for item in r.output)
        call = next((i for i in r.output if i.type == "function_call"), None)
        self.pending = call.call_id if call else None
        if call is None:
            return None
        try:
            args = json.loads(call.arguments)
        except json.JSONDecodeError:
            args = {"invalid_json": call.arguments}
        return call.name, args


AGENTS = {"claude": ClaudeAgent, "gpt": GPTAgent}
