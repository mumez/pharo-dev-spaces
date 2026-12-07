"""Codex CLI slot launch."""

import json

from pds.agents.support import register_agent, run_agent
from pds.mcp_config import _stdio_smalltalk_dev_servers
from pds.slot import slot_ports


def codex_config_overrides(sis_port):
    """Return Codex `--config` arguments for the smalltalk-dev MCP servers."""
    overrides = []
    for name, server in _stdio_smalltalk_dev_servers(sis_port).items():
        prefix = f"mcp_servers.{name}"
        overrides.extend(
            [
                "--config",
                f"{prefix}.command={json.dumps(server['command'])}",
                "--config",
                f"{prefix}.args={json.dumps(server['args'])}",
            ]
        )
        for environment_name, value in server.get("env", {}).items():
            overrides.extend(
                [
                    "--config",
                    f"{prefix}.env.{environment_name}={json.dumps(value)}",
                ]
            )
    return overrides


def codex_command(workdir, sis_port, arguments):
    """Assemble the Codex command for a workdir and slot SIS port."""
    return [
        "codex",
        "--cd",
        str(workdir),
        *codex_config_overrides(sis_port),
        *arguments,
    ]


def launch(layout, slot_number, arguments, workdir=None):
    """Replace this process with Codex connected to the slot's image."""
    sis_port = slot_ports(layout, slot_number)["sis"]
    run_agent(
        layout,
        slot_number,
        lambda resolved: codex_command(resolved, sis_port, arguments),
        agent="codex",
        workdir=workdir,
    )


def register(slot_actions):
    register_agent(
        slot_actions,
        name="codex",
        help="run Codex with MCP pointed at the slot",
        workdir_help="directory Codex uses as its workspace (default: cwd)",
        launch=launch,
        arguments_dest="codex_arguments",
    )
