"""Coding agents launched by `pds slot N <agent>`.

Add an agent by creating a module with `register` and `launch`, then appending
its module name to `_AGENT_NAMES`.
"""

import importlib

_AGENT_NAMES = ("claude", "cursor_agent", "opencode", "agy", "codex", "pi", "grok")
AGENTS = tuple(importlib.import_module(f"pds.agents.{name}") for name in _AGENT_NAMES)


def register_slot_agents(slot_actions):
    for agent in AGENTS:
        agent.register(slot_actions)
