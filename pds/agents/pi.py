"""Pi slot launch.

Pi loads `<workdir>/.pi/mcp.json` after the project is trusted.
`pds slot N pi [--workdir DIR]` uses DIR (default: cwd), merges smalltalk
servers into that directory's `.pi/mcp.json` with `"SIS_PORT": "${SIS_PORT}"`
(Pi expands `${NAME}` in `env`), and sets `SIS_PORT` to the slot's SIS port in
the process environment. Pi has no directory flag, so pds changes into DIR
before exec. pds passes `--approve` so that project file is read for this
process, unless the arguments already choose project trust. pds warns when it
changes the file.
"""

from pathlib import Path

from pds.agents.support import register_agent, run_agent
from pds.mcp_config import _merge_smalltalk_dev_servers, _stdio_smalltalk_dev_servers

_PROJECT_TRUST_FLAGS = frozenset({"-a", "--approve", "-na", "--no-approve"})


def pi_smalltalk_dev_servers():
    """smalltalk-dev MCP servers for Pi: port from process env via Pi's `${NAME}` expansion."""
    return _stdio_smalltalk_dev_servers("${SIS_PORT}")


def pi_mcp_config(existing=None):
    """Pi MCP config: merge pds servers into any existing `.pi/mcp.json`.

    Existing servers are kept; smalltalk-dev overrides same-named project
    servers. SIS_PORT is `${SIS_PORT}`.
    """
    existing = existing or {}
    return {
        **existing,
        "mcpServers": {
            **existing.get("mcpServers", {}),
            **pi_smalltalk_dev_servers(),
        },
    }


def write_pi_mcp_config(workdir):
    """Merge pds MCP servers into workdir/.pi/mcp.json (create if missing)."""
    return _merge_smalltalk_dev_servers(
        workdir,
        Path(".pi") / "mcp.json",
        pi_mcp_config,
        "pds: warning: merged smalltalk MCP servers into {path} "
        "(SIS_PORT=${{SIS_PORT}}); outside pds set SIS_PORT yourself or the smalltalk servers will not start.",
    )


def _arguments_choose_project_trust(arguments):
    """True when a Pi trust flag appears before `--`.

    Tokens after `--` are the prompt, so a message that is exactly `-a` or
    `--approve` must not suppress the injected `--approve`.
    """
    for argument in arguments:
        if argument == "--":
            return False
        if argument in _PROJECT_TRUST_FLAGS:
            return True
    return False


def pi_command(arguments):
    """Assemble the pi argv, trusting the project so `.pi/mcp.json` is loaded."""
    command = ["pi"]
    if not _arguments_choose_project_trust(arguments):
        command.append("--approve")
    command.extend(arguments)
    return command


def launch(layout, slot_number, arguments, workdir=None):
    """Replace this process with Pi connected to the slot's image, running in the workdir."""
    run_agent(
        layout,
        slot_number,
        pi_command(arguments),
        agent="pi",
        workdir=workdir,
        prepare=lambda layout, slot_number, resolved: write_pi_mcp_config(resolved),
        chdir=True,
    )


def register(slot_actions):
    register_agent(
        slot_actions,
        name="pi",
        help="run Pi with MCP pointed at the slot",
        workdir_help="directory Pi runs in and for .pi/mcp.json (default: cwd)",
        launch=launch,
        arguments_dest="pi_arguments",
    )
