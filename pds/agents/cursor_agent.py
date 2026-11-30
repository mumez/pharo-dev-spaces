"""Cursor Agent slot launch.

Cursor loads `<workdir>/.cursor/mcp.json`.
`pds slot N cursor-agent [--workdir DIR]` uses DIR (default: cwd) as
`cursor-agent --workspace`, merges smalltalk servers into that directory's
`.cursor/mcp.json` with `"SIS_PORT": "${env:SIS_PORT}"`, and sets
`SIS_PORT` to the slot's SIS port in the process environment. Cursor does not support
`${env:NAME:-default}`, so opening the project outside pds may leave an unset
SIS_PORT; pds warns when it changes the file.
"""

from pathlib import Path

from pds.agents.support import register_agent, run_agent
from pds.mcp_config import _merge_smalltalk_dev_servers, _stdio_smalltalk_dev_servers


def cursor_smalltalk_dev_servers():
    """smalltalk-dev MCP servers for Cursor: port from process env via Cursor's `${env:NAME}` expansion."""
    return _stdio_smalltalk_dev_servers("${env:SIS_PORT}")


def cursor_mcp_config(existing=None):
    """Cursor MCP config: merge pds servers into any existing `.cursor/mcp.json`.

    Existing servers are kept; smalltalk-dev overrides same-named project
    servers. SIS_PORT is `${env:SIS_PORT}` (no `:-default` in Cursor).
    """
    existing = existing or {}
    return {
        **existing,
        "mcpServers": {
            **existing.get("mcpServers", {}),
            **cursor_smalltalk_dev_servers(),
        },
    }


def write_cursor_mcp_config(workdir):
    """Merge pds MCP servers into workdir/.cursor/mcp.json (create if missing)."""
    return _merge_smalltalk_dev_servers(
        workdir,
        Path(".cursor") / "mcp.json",
        cursor_mcp_config,
        "pds: warning: merged smalltalk MCP servers into {path} "
        "(SIS_PORT=${{env:SIS_PORT}}); outside pds set SIS_PORT or expect port 8086. "
        "Cursor does not support ${{env:SIS_PORT:-8086}}.",
    )


def cursor_agent_command(workdir, cursor_arguments, approve_mcps=False):
    """Assemble the cursor-agent argv for a workdir."""
    command = ["cursor-agent", "--workspace", str(workdir)]
    if approve_mcps:
        command.append("--approve-mcps")
    command.extend(cursor_arguments)
    return command


def _add_arguments(parser):
    parser.add_argument(
        "--approve-mcps",
        action="store_true",
        help="pass --approve-mcps to cursor-agent (auto-approves all MCP servers Cursor loads)",
    )


def launch(layout, slot_number, arguments, workdir=None, approve_mcps=False):
    """Replace this process with Cursor Agent connected to the slot's image."""
    run_agent(
        layout,
        slot_number,
        lambda resolved: cursor_agent_command(resolved, arguments, approve_mcps=approve_mcps),
        workdir=workdir,
        prepare=lambda layout, slot_number, resolved: write_cursor_mcp_config(resolved),
    )


def register(slot_actions):
    register_agent(
        slot_actions,
        name="cursor-agent",
        help="run Cursor Agent with MCP pointed at the slot",
        workdir_help="directory used as cursor-agent --workspace and for .cursor/mcp.json (default: cwd)",
        launch=lambda *args, **kwargs: launch(*args, **kwargs),
        arguments_dest="cursor_agent_arguments",
        add_arguments=_add_arguments,
        option_names=("approve_mcps",),
    )
