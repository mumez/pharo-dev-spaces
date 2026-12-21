"""Grok slot launch.

Grok loads `<workdir>/.grok/config.toml`.
`pds slot N grok [--workdir DIR]` uses DIR (default: cwd) as `grok --cwd`,
merges smalltalk servers into that directory's `.grok/config.toml` with
`SIS_PORT = "${SIS_PORT}"` (Grok expands `${VAR}` in env), and sets `SIS_PORT`
to the slot's SIS port in the process environment. Project MCP servers run only
after the folder is trusted, so pds passes `--trust` unless the arguments
already include it. pds warns when it changes the file.
"""

import json
import re
import sys
import tomllib
from datetime import date, datetime, time
from pathlib import Path

from pds.agents.support import register_agent, run_agent
from pds.mcp_config import _stdio_smalltalk_dev_servers

_BARE_KEY = re.compile(r"^[A-Za-z0-9_-]+$")
_CONFIG_RELPATH = Path(".grok") / "config.toml"


def grok_smalltalk_dev_servers():
    """smalltalk-dev MCP servers for Grok: port from process env via Grok's `${VAR}` expansion."""
    return _stdio_smalltalk_dev_servers("${SIS_PORT}")


def grok_mcp_config(existing=None):
    """Grok MCP config: merge pds servers into any existing `.grok/config.toml`.

    Existing servers and other project tables are kept; smalltalk-dev overrides
    same-named project servers. SIS_PORT is `${SIS_PORT}`.
    """
    existing = existing or {}
    return {
        **existing,
        "mcp_servers": {
            **existing.get("mcp_servers", {}),
            **grok_smalltalk_dev_servers(),
        },
    }


def write_grok_mcp_config(workdir):
    """Merge pds MCP servers into workdir/.grok/config.toml (create if missing)."""
    path = Path(workdir) / _CONFIG_RELPATH
    if not path.resolve().is_relative_to(Path(workdir).resolve()):
        raise FileExistsError(
            f"pds: refusing to merge into {path}: a symlink resolves it outside the workdir; "
            "remove it or point it inside the workdir"
        )
    before = path.read_text() if path.exists() else None
    written = _write_mcp_toml(path, grok_mcp_config(existing=_read_mcp_toml(path)))
    after = written.read_text()
    if before != after:
        print(
            f"pds: warning: merged smalltalk MCP servers into {path} "
            "(SIS_PORT=${SIS_PORT}); outside pds set SIS_PORT yourself or the smalltalk servers will not start.",
            file=sys.stderr,
        )
    return written


def grok_command(workdir, arguments):
    """Assemble the grok argv, trusting the project so `.grok/config.toml` MCP servers start."""
    command = ["grok", "--cwd", str(workdir)]
    if not _arguments_include_trust(arguments):
        command.append("--trust")
    command.extend(arguments)
    return command


def launch(layout, slot_number, arguments, workdir=None):
    """Replace this process with Grok connected to the slot's image."""
    run_agent(
        layout,
        slot_number,
        lambda resolved: grok_command(resolved, arguments),
        agent="grok",
        workdir=workdir,
        prepare=lambda layout, slot_number, resolved: write_grok_mcp_config(resolved),
    )


def register(slot_actions):
    register_agent(
        slot_actions,
        name="grok",
        help="run Grok with MCP pointed at the slot",
        workdir_help="directory used as grok --cwd and for .grok/config.toml (default: cwd)",
        launch=launch,
        arguments_dest="grok_arguments",
    )


def _arguments_include_trust(arguments):
    """True when `--trust` appears before `--`.

    Tokens after `--` are the prompt, so a message that is exactly `--trust`
    must not suppress the injected `--trust`.
    """
    for argument in arguments:
        if argument == "--":
            return False
        if argument == "--trust":
            return True
    return False


def _read_mcp_toml(path):
    if not path.exists():
        return {}
    return tomllib.loads(path.read_text())


def _write_mcp_toml(path, config):
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(_toml_dumps(config))
    return path


def _toml_dumps(config):
    lines = []
    _dump_table(config, (), lines)
    text = "\n".join(lines).strip()
    return f"{text}\n" if text else ""


def _dump_table(table, prefix, lines, *, array_item=False):
    scalars = []
    nested = []
    arrays_of_tables = []
    for key, value in table.items():
        if isinstance(value, dict):
            nested.append((key, value))
        elif _is_array_of_tables(value):
            arrays_of_tables.append((key, value))
        else:
            scalars.append((key, value))
    if prefix and (array_item or scalars or (not nested and not arrays_of_tables)):
        if lines and lines[-1] != "":
            lines.append("")
        joined = ".".join(_toml_key(part) for part in prefix)
        lines.append(f"[[{joined}]]" if array_item else f"[{joined}]")
    for key, value in scalars:
        lines.append(f"{_toml_key(key)} = {_toml_inline(value)}")
    for key, value in nested:
        _dump_table(value, prefix + (key,), lines)
    for key, items in arrays_of_tables:
        for item in items:
            _dump_table(item, prefix + (key,), lines, array_item=True)


def _is_array_of_tables(value):
    return isinstance(value, list) and bool(value) and all(isinstance(item, dict) for item in value)


def _toml_key(key):
    if not isinstance(key, str):
        raise TypeError(f"TOML keys must be strings, got {type(key).__name__}")
    return key if _BARE_KEY.fullmatch(key) else json.dumps(key, ensure_ascii=False)


def _toml_inline(value):
    if isinstance(value, list):
        if _is_array_of_tables(value):
            raise TypeError("array of tables cannot be written inline")
        return "[" + ", ".join(_toml_inline(item) for item in value) + "]"
    if isinstance(value, dict):
        inner = ", ".join(f"{_toml_key(key)} = {_toml_inline(item)}" for key, item in value.items())
        return "{ " + inner + " }" if inner else "{}"
    return _toml_scalar(value)


def _toml_scalar(value):
    if isinstance(value, bool):
        return "true" if value else "false"
    if isinstance(value, int):
        return str(value)
    if isinstance(value, float):
        return repr(value)
    if isinstance(value, str):
        return json.dumps(value, ensure_ascii=False)
    if isinstance(value, datetime | date | time):
        return value.isoformat()
    raise TypeError(f"unsupported TOML value: {type(value).__name__}")
