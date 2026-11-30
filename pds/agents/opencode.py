"""opencode slot launch.

opencode loads `<workdir>/opencode.json`.
`pds slot N opencode [--workdir DIR]` uses DIR (default: cwd), merges smalltalk
servers into that directory's `opencode.json` with
`"SIS_PORT": "{env:SIS_PORT}"` (opencode uses single-brace `{env:NAME}`
expansion), and sets `SIS_PORT` to the slot's SIS port in the process environment. opencode has
no directory flag, so pds changes directory before exec. pds warns when it
changes the file.
"""

from pathlib import Path

from pds.agents.support import register_agent, run_agent
from pds.mcp_config import SMALLTALK_INTEROP, SMALLTALK_VALIDATOR, _merge_smalltalk_dev_servers


def opencode_smalltalk_dev_servers():
    """smalltalk-dev MCP servers for opencode: port from process env via opencode's `{env:NAME}` expansion."""
    return {
        "smalltalk-interop": {
            "type": "local",
            "command": ["uvx", "--from", SMALLTALK_INTEROP, "smalltalk-interop-mcp-server"],
            "environment": {"SIS_PORT": "{env:SIS_PORT}"},
        },
        "smalltalk-validator": {
            "type": "local",
            "command": ["uvx", "--from", SMALLTALK_VALIDATOR, "smalltalk-validator-mcp-server"],
        },
    }


def opencode_mcp_config(existing=None):
    """opencode MCP config: merge pds servers into any existing `opencode.json`.

    Existing servers are kept; smalltalk-dev overrides same-named project
    servers. SIS_PORT is `{env:SIS_PORT}`.
    """
    existing = existing or {}
    return {
        **existing,
        "mcp": {
            **existing.get("mcp", {}),
            **opencode_smalltalk_dev_servers(),
        },
    }


def write_opencode_mcp_config(workdir):
    """Merge pds MCP servers into workdir/opencode.json (create if missing)."""
    return _merge_smalltalk_dev_servers(
        workdir,
        Path("opencode.json"),
        opencode_mcp_config,
        "pds: warning: merged smalltalk MCP servers into {path} "
        "(SIS_PORT={{env:SIS_PORT}}); outside pds set SIS_PORT or expect port 8086.",
    )


def launch(layout, slot_number, arguments, workdir=None):
    """Replace this process with opencode connected to the slot's image, running in the workdir."""
    run_agent(
        layout,
        slot_number,
        ["opencode", *arguments],
        workdir=workdir,
        prepare=lambda layout, slot_number, resolved: write_opencode_mcp_config(resolved),
        chdir=True,
    )


def register(slot_actions):
    register_agent(
        slot_actions,
        name="opencode",
        help="run opencode with MCP pointed at the slot",
        workdir_help="directory opencode runs in and for opencode.json (default: cwd)",
        launch=lambda *args, **kwargs: launch(*args, **kwargs),
        arguments_dest="opencode_arguments",
    )
