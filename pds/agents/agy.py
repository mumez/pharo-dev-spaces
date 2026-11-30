"""Antigravity CLI slot launch.

agy loads `<workdir>/.agents/mcp_config.json`.
`pds slot N agy [--workdir DIR]` uses DIR (default: cwd), merges smalltalk
servers into that directory's `.agents/mcp_config.json` with
`"SIS_PORT": "<port>"`, and sets `SIS_PORT` to the slot's SIS port in the
process environment. Antigravity does not expand environment variables in MCP
configs, so the port is baked into the config directly. agy has no directory
flag, so pds changes directory before exec. pds warns when it changes the file.
"""

from pathlib import Path

from pds.agents.support import register_agent, run_agent
from pds.mcp_config import _merge_smalltalk_dev_servers, _stdio_smalltalk_dev_servers
from pds.slot import slot_ports


def agy_smalltalk_dev_servers(sis_port=None):
    """smalltalk-dev MCP servers for Antigravity CLI.

    Antigravity does not expand environment variables in MCP configs, so the port
    is embedded literally rather than using env interpolation.
    """
    return _stdio_smalltalk_dev_servers(sis_port)


def agy_mcp_config(existing=None, sis_port=None):
    """Antigravity CLI MCP config: merge pds servers into any existing `.agents/mcp_config.json`.

    Existing servers are kept; smalltalk-dev overrides same-named project
    servers. SIS_PORT is set to the slot's SIS port.
    """
    existing = existing or {}
    return {
        **existing,
        "mcpServers": {
            **existing.get("mcpServers", {}),
            **agy_smalltalk_dev_servers(sis_port=sis_port),
        },
    }


def write_agy_mcp_config(workdir, sis_port=None):
    """Merge pds MCP servers into workdir/.agents/mcp_config.json (create if missing)."""
    warning = (
        f"pds: warning: merged smalltalk MCP servers into {{path}} (SIS_PORT={sis_port}); "
        f"outside pds expect port {sis_port}."
        if sis_port is not None
        else "pds: warning: merged smalltalk MCP servers into {path}."
    )
    return _merge_smalltalk_dev_servers(
        workdir,
        Path(".agents") / "mcp_config.json",
        lambda existing: agy_mcp_config(existing, sis_port=sis_port),
        warning,
    )


def launch(layout, slot_number, arguments, workdir=None):
    """Replace this process with Antigravity CLI connected to the slot's image, running in the workdir."""

    def prepare(layout, slot_number, resolved):
        write_agy_mcp_config(resolved, sis_port=slot_ports(layout, slot_number)["sis"])

    run_agent(
        layout,
        slot_number,
        ["agy", *arguments],
        workdir=workdir,
        prepare=prepare,
        chdir=True,
    )


def register(slot_actions):
    register_agent(
        slot_actions,
        name="agy",
        help="run Antigravity CLI with MCP pointed at the slot",
        workdir_help="directory agy runs in and for .agents/mcp_config.json (default: cwd)",
        launch=lambda *args, **kwargs: launch(*args, **kwargs),
        arguments_dest="agy_arguments",
    )
