"""Grok slot launch.

Grok loads `<workdir>/.grok/config.toml`.
`pds slot N grok [--workdir DIR]` uses DIR (default: cwd) as `grok --cwd`,
merges smalltalk servers into that directory's `.grok/config.toml` with
`SIS_PORT = "${SIS_PORT}"` (Grok expands `${VAR}` in env), and sets `SIS_PORT`
to the slot's SIS port in the process environment. Project MCP servers run only
after the folder is trusted, so pds passes `--trust` unless the arguments
already include it. The merge edits only the smalltalk tables, so comments and
other tables stay. pds warns when it changes the file.
"""

import re
import tomllib
from pathlib import Path

from pds.agents.support import arguments_choose_before_double_dash, register_agent, run_agent
from pds.mcp_config import SMALLTALK_INTEROP, SMALLTALK_VALIDATOR, _merge_config_file, _stdio_smalltalk_dev_servers

_CONFIG_RELPATH = Path(".grok") / "config.toml"
_REPLACED_SERVERS = frozenset({"smalltalk-interop", "smalltalk-validator"})
_TABLE_HEADER = re.compile(r"^\s*(\[\[?)([^\]]+?)(\]\]?)\s*(?:#.*)?$")
_ASSIGNMENT = re.compile(r'^\s*(?:"([^"]+)"|\'([^\']+)\'|([A-Za-z0-9_-]+))\s*=')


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
    return _merge_config_file(
        workdir,
        _CONFIG_RELPATH,
        _merge_grok_config_file,
        "pds: warning: merged smalltalk MCP servers into {path} "
        "(SIS_PORT=${{SIS_PORT}}); outside pds set SIS_PORT yourself or the smalltalk servers will not start.",
    )


def grok_command(workdir, arguments):
    """Assemble the grok argv, trusting the project so `.grok/config.toml` MCP servers start."""
    command = ["grok", "--cwd", str(workdir)]
    if not arguments_choose_before_double_dash(arguments, {"--trust"}):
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


def _merge_grok_config_file(path):
    existing = path.read_text() if path.exists() else ""
    if existing.strip():
        tomllib.loads(existing)
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(_merged_grok_config_text(existing))


def _merged_grok_config_text(existing):
    kept = _without_replaced_tables(existing).rstrip()
    tables = _smalltalk_tables_text()
    if not kept:
        return tables
    return f"{kept}\n\n{tables}"


def _smalltalk_tables_text():
    interop_args = ", ".join(
        f'"{argument}"' for argument in ("--from", SMALLTALK_INTEROP, "smalltalk-interop-mcp-server")
    )
    validator_args = ", ".join(
        f'"{argument}"' for argument in ("--from", SMALLTALK_VALIDATOR, "smalltalk-validator-mcp-server")
    )
    return (
        "[mcp_servers.smalltalk-interop]\n"
        'command = "uvx"\n'
        f"args = [{interop_args}]\n"
        "\n"
        "[mcp_servers.smalltalk-interop.env]\n"
        'SIS_PORT = "${SIS_PORT}"\n'
        "\n"
        "[mcp_servers.smalltalk-validator]\n"
        'command = "uvx"\n'
        f"args = [{validator_args}]\n"
    )


def _without_replaced_tables(text):
    """Drop the smalltalk server tables, leaving comments and every other line in place."""
    lines = text.splitlines(keepends=True)
    kept = []
    index = 0
    current = ()
    skipping = False
    while index < len(lines):
        line = lines[index]
        header = _TABLE_HEADER.match(line.rstrip("\r\n"))
        if header:
            current = tuple(_toml_path_parts(header.group(2)))
            skipping = _is_replaced_table(current)
            if not skipping:
                kept.append(line)
            index += 1
            continue
        if skipping:
            if _is_blank_or_comment(line):
                kept.append(line)
            index += 1
            continue
        if current == ("mcp_servers",) and _assignment_name(line) in _REPLACED_SERVERS:
            index = _skip_assignment(lines, index)
            continue
        kept.append(line)
        index += 1
    return "".join(kept)


def _is_replaced_table(parts):
    return len(parts) >= 2 and parts[0] == "mcp_servers" and parts[1] in _REPLACED_SERVERS


def _is_blank_or_comment(line):
    stripped = line.strip()
    return not stripped or stripped.startswith("#")


def _assignment_name(line):
    match = _ASSIGNMENT.match(line)
    if not match:
        return None
    return next(group for group in match.groups() if group is not None)


def _skip_assignment(lines, start):
    """Index after a TOML assignment that may span lines (inline tables and arrays)."""
    depth = 0
    in_string = None
    escape = False
    index = start
    while index < len(lines):
        for character in lines[index]:
            if in_string == "basic":
                if escape:
                    escape = False
                elif character == "\\":
                    escape = True
                elif character == '"':
                    in_string = None
                continue
            if in_string == "literal":
                if character == "'":
                    in_string = None
                continue
            if character == "#":
                break
            if character == '"':
                in_string = "basic"
            elif character == "'":
                in_string = "literal"
            elif character in "{[":
                depth += 1
            elif character in "}]":
                depth -= 1
        index += 1
        if in_string is None and depth <= 0:
            return index
    return index


def _toml_path_parts(text):
    parts = []
    index = 0
    text = text.strip()
    while index < len(text):
        if text[index] in "\"'":
            quote = text[index]
            end = text.find(quote, index + 1)
            if end == -1:
                parts.append(text[index + 1 :])
                break
            parts.append(text[index + 1 : end])
            index = end + 1
        else:
            end = text.find(".", index)
            if end == -1:
                parts.append(text[index:].strip())
                break
            parts.append(text[index:end].strip())
            index = end
        if index < len(text) and text[index] == ".":
            index += 1
    return parts
