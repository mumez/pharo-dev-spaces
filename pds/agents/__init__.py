"""Coding agents launched by `pds slot N <agent>`.

Add an agent by creating a module with `register` and `launch`, then appending it to `AGENTS`.
"""

from pds.agents import agy, claude, cursor_agent, opencode

AGENTS = (claude, cursor_agent, opencode, agy)


def register_slot_agents(slot_actions):
    for agent in AGENTS:
        agent.register(slot_actions)
