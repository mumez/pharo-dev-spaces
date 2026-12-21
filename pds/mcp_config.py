"""Shared MCP config merge and slot process launch for coding agents.

Per-agent CLI commands and MCP server shapes live in `pds.agents`. This module
reads and writes JSONC config files, refuses symlinks that resolve outside the
workdir, and replaces the process with `SIS_PORT` set to the slot's SIS port.
"""

SMALLTALK_INTEROP = "git+https://github.com/mumez/smalltalk-interop-mcp-server.git"
SMALLTALK_VALIDATOR = "git+https://github.com/mumez/smalltalk-validator-mcp-server.git@main"

import json
import os
import sys
from pathlib import Path

from pds.slot import is_slot_running, slot_ports


def _stdio_smalltalk_dev_servers(sis_port=None):
    """Stdio smalltalk-dev MCP servers (used by Cursor, agy, Pi, and Grok)."""
    server = {
        "command": "uvx",
        "args": ["--from", SMALLTALK_INTEROP, "smalltalk-interop-mcp-server"],
    }
    if sis_port is not None:
        server["env"] = {"SIS_PORT": str(sis_port)}
    return {
        "smalltalk-interop": server,
        "smalltalk-validator": {
            "command": "uvx",
            "args": ["--from", SMALLTALK_VALIDATOR, "smalltalk-validator-mcp-server"],
        },
    }


def _skip_jsonc_comment(text, i):
    """Index just past a `//` or `/* */` comment starting at i (i itself when there is none)."""
    if text.startswith("//", i):
        end = text.find("\n", i)
        return len(text) if end == -1 else end
    if text.startswith("/*", i):
        end = text.find("*/", i + 2)
        return len(text) if end == -1 else end + 2
    return i


def _skip_jsonc_ws_and_comments(text, i):
    while i < len(text):
        if text[i] in " \t\r\n":
            i += 1
            continue
        after_comment = _skip_jsonc_comment(text, i)
        if after_comment == i:
            break
        i = after_comment
    return i


def _jsonc_to_json(text):
    """Strip JSONC comments and trailing commas so strict `json.loads` can parse them."""
    out = []
    i = 0
    n = len(text)
    in_string = False
    escape = False
    while i < n:
        c = text[i]
        if in_string:
            out.append(c)
            if escape:
                escape = False
            elif c == "\\":
                escape = True
            elif c == '"':
                in_string = False
            i += 1
        elif c == '"':
            in_string = True
            out.append(c)
            i += 1
        elif (after_comment := _skip_jsonc_comment(text, i)) != i:
            i = after_comment
        elif c == ",":
            j = _skip_jsonc_ws_and_comments(text, i + 1)
            if j < n and text[j] in "}]":
                i += 1
            else:
                out.append(c)
                i += 1
        else:
            out.append(c)
            i += 1
    return "".join(out)


def _read_mcp_json(path):
    if not path.exists():
        return {}
    return json.loads(_jsonc_to_json(path.read_text()))


def _write_mcp_json(path, config):
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(config, indent=2) + "\n")
    return path


def agent_workdir(workdir=None):
    """Directory the agent works in (`--workdir`, or cwd)."""
    workdir = Path(workdir or os.getcwd()).resolve()
    if not workdir.is_dir():
        raise FileNotFoundError(f"workdir does not exist: {workdir}")
    return workdir


def _merge_config_file(workdir, config_relpath, update, warning_template):
    """Update workdir/<config_relpath> and warn when its text changes.

    Refuses when the config path, or any directory on the way to it, is a symlink
    resolving outside the workdir, so a repo-provided symlink cannot rewrite a file
    outside it (e.g. the user's global opencode.json). `update` reads and writes the file.
    """
    path = Path(workdir) / config_relpath
    if not path.resolve().is_relative_to(Path(workdir).resolve()):
        raise FileExistsError(
            f"pds: refusing to merge into {path}: a symlink resolves it outside the workdir; "
            "remove it or point it inside the workdir"
        )
    before = path.read_text() if path.exists() else None
    update(path)
    after = path.read_text() if path.exists() else None
    if before != after:
        print(warning_template.format(path=path), file=sys.stderr)
    return path


def _merge_smalltalk_dev_servers(workdir, config_relpath, build_config, warning_template):
    """Merge smalltalk MCP servers into a JSON config, warning when the file changes."""

    def update(path):
        _write_mcp_json(path, build_config(existing=_read_mcp_json(path)))

    return _merge_config_file(workdir, config_relpath, update, warning_template)


def warn_if_slot_stopped(layout, slot_number):
    if not is_slot_running(layout, slot_number):
        print(
            f"pds: warning: slot{slot_number} is not running; start it with `pds slot {slot_number} up`",
            file=sys.stderr,
        )


def exec_with_slot_port(layout, slot_number, command):
    os.environ["SIS_PORT"] = str(slot_ports(layout, slot_number)["sis"])
    os.execvp(command[0], command)
