"""Claude Code slot launch.

The smalltalk-dev plugin (>= 2.4.0) reads `${SIS_PORT:-8086}`, so
`pds slot N claude [--workdir DIR]` only sets `SIS_PORT` to the slot's SIS port and runs plain
`claude` in DIR (default: cwd), keeping user and project MCP servers. Claude
has no directory flag, so pds changes directory before exec. pds warns when the
installed plugin still has a fixed port.
"""

import json
import os
import sys
from pathlib import Path

from pds.agents.support import register_agent, run_agent


def _claude_config_dir():
    return Path(os.environ.get("CLAUDE_CONFIG_DIR") or Path.home() / ".claude")


def installed_smalltalk_dev_plugin_follows_sis_port():
    """Whether every installed smalltalk-dev plugin's `.mcp.json` reads `${SIS_PORT...}`.

    Best-effort: `installed_plugins.json` is owned by Claude, so a missing,
    unreadable, or unexpectedly shaped file yields False instead of raising.
    """
    installed_file = _claude_config_dir() / "plugins" / "installed_plugins.json"
    try:
        plugins = json.loads(installed_file.read_text()).get("plugins", {})
        installs = [
            install
            for name, plugin_installs in plugins.items()
            if name.startswith("smalltalk-dev@")
            for install in plugin_installs
        ]
        return bool(installs) and all(
            "${SIS_PORT" in (Path(install["installPath"]) / ".mcp.json").read_text() for install in installs
        )
    except (OSError, ValueError, KeyError, TypeError, AttributeError):
        return False


def _warn_unless_smalltalk_dev_plugin_follows_sis_port():
    if not installed_smalltalk_dev_plugin_follows_sis_port():
        print(
            "pds: warning: installed smalltalk-dev plugin does not read SIS_PORT (needs >= 2.4.0); "
            "smalltalk-interop may connect to port 8086 instead of this slot. "
            "Update it with `claude plugin update smalltalk-dev@smalltalk-dev-marketplace`.",
            file=sys.stderr,
        )


def launch(layout, slot_number, arguments, workdir=None):
    """Replace this process with Claude Code connected to the slot's image, running in the workdir."""
    run_agent(
        layout,
        slot_number,
        ["claude", *arguments],
        workdir=workdir,
        chdir=True,
        preflight=_warn_unless_smalltalk_dev_plugin_follows_sis_port,
    )


def register(slot_actions):
    register_agent(
        slot_actions,
        name="claude",
        help="run Claude Code with MCP pointed at the slot",
        workdir_help="directory claude runs in (default: cwd)",
        launch=lambda *args, **kwargs: launch(*args, **kwargs),
        arguments_dest="claude_arguments",
    )
