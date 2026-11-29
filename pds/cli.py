import argparse
import json
import sys

from pds.baseline import project_entry
from pds.config import nearest_config
from pds.dev_base import prepare_dev_base, run_dev_base
from pds.layout import Layout, resolved_root
from pds.mcp_config import launch_agy, launch_claude, launch_cursor_agent, launch_opencode
from pds.pharo import build_sis_port_setting, standalone_sis_port_setting
from pds.projects import DEFAULT_BRANCH, add_project_entry
from pds.setup_plain import setup_plain
from pds.slot import (
    SLOT_NUMBERS,
    SlotOverlayError,
    SlotTestFailure,
    reset_slot,
    slot_start_port_setting,
    slot_status,
    start_slot,
    stop_slot,
)
from pds.snapshot import SnapshotTestFailure, build_snapshot


def build_parser():
    parser = argparse.ArgumentParser(prog="pds", description="Pharo dev spaces for AI coding agents")
    parser.set_defaults(needs_layout=True)
    commands = parser.add_subparsers(dest="command", required=True)

    setup_plain_parser = commands.add_parser("setup-plain", help="download a plain Pharo image + VM")
    setup_plain_parser.add_argument("--version", default="140", help="Pharo version for get.pharo.org (e.g. 140)")
    setup_plain_parser.add_argument("--force", action="store_true", help="replace an existing plain-pharo/")
    setup_plain_parser.set_defaults(handler=lambda layout, args: setup_plain(layout, args.version, args.force))

    prepare_dev_base_parser = commands.add_parser(
        "prepare-dev-base", help="plain + pds/st/libs/*.st (via load_libs.st) -> dev-base/"
    )
    prepare_dev_base_parser.add_argument("--force", action="store_true", help="replace an existing dev-base/")
    prepare_dev_base_parser.set_defaults(handler=lambda layout, args: prepare_dev_base(layout, args.force))

    run_dev_base_parser = commands.add_parser("run-dev-base", help="open dev-base in the GUI (verification)")
    run_dev_base_parser.set_defaults(handler=lambda layout, args: run_dev_base(layout))

    slot_parser = commands.add_parser("slot", help="manage the fixed slots slot1..5: pds slot N <action>")
    slot_parser.add_argument("slot_number", type=int, choices=SLOT_NUMBERS)
    slot_actions = slot_parser.add_subparsers(dest="slot_action", required=True)
    reset_parser = slot_actions.add_parser("reset", help="recreate the slot from snapshots/current (or dev-base)")
    reset_parser.add_argument(
        "--ref",
        action="append",
        default=None,
        metavar="NAME:BRANCH",
        help="overlay this repository at origin/BRANCH (repeatable; replaces the saved refs)",
    )
    reset_parser.add_argument("--load", action="store_true", help="overlay the refs saved in the slot's refs.json")
    reset_parser.add_argument(
        "--test",
        action=argparse.BooleanOptionalAction,
        default=None,
        help="run project tests after an overlay (default: run them; --no-test skips)",
    )
    reset_parser.add_argument(
        "--clear-refs",
        action="store_true",
        help="drop saved refs and recreate a clean snapshot copy",
    )
    reset_parser.set_defaults(handler=reset_from_cli)
    for action, handler, help_text in (
        ("up", start_slot, "start the slot headless on its SIS port (default 8086+N)"),
        ("down", stop_slot, "stop the slot"),
    ):
        action_parser = slot_actions.add_parser(action, help=help_text)
        action_parser.set_defaults(handler=lambda layout, args, handler=handler: handler(layout, args.slot_number))

    status_parser = slot_actions.add_parser("status", help="print whether the slot has an image and is running (JSON)")
    status_parser.set_defaults(handler=lambda layout, args: print_json(slot_status(layout, args.slot_number)))

    gui_parser = slot_actions.add_parser("gui", help="start the slot with pharo-ui (interactive development)")
    gui_parser.set_defaults(handler=lambda layout, args: start_slot(layout, args.slot_number, gui=True))

    claude_parser = slot_actions.add_parser("claude", help="run Claude Code with MCP pointed at the slot")
    claude_parser.add_argument("--workdir", default=None, help="directory claude runs in (default: cwd)")
    claude_parser.add_argument("claude_arguments", nargs=argparse.REMAINDER, help="passed to claude (after --)")
    claude_parser.set_defaults(
        handler=lambda layout, args: launch_claude(
            layout,
            args.slot_number,
            without_leading_double_dash(args.claude_arguments),
            workdir=args.workdir,
        )
    )

    cursor_agent_parser = slot_actions.add_parser("cursor-agent", help="run Cursor Agent with MCP pointed at the slot")
    cursor_agent_parser.add_argument(
        "--workdir",
        default=None,
        help="directory used as cursor-agent --workspace and for .cursor/mcp.json (default: cwd)",
    )
    cursor_agent_parser.add_argument(
        "--approve-mcps",
        action="store_true",
        help="pass --approve-mcps to cursor-agent (auto-approves all MCP servers Cursor loads)",
    )
    cursor_agent_parser.add_argument(
        "cursor_agent_arguments", nargs=argparse.REMAINDER, help="passed to cursor-agent (after --)"
    )
    cursor_agent_parser.set_defaults(
        handler=lambda layout, args: launch_cursor_agent(
            layout,
            args.slot_number,
            without_leading_double_dash(args.cursor_agent_arguments),
            workdir=args.workdir,
            approve_mcps=args.approve_mcps,
        )
    )

    opencode_parser = slot_actions.add_parser("opencode", help="run opencode with MCP pointed at the slot")
    opencode_parser.add_argument(
        "--workdir",
        default=None,
        help="directory opencode runs in and for opencode.json (default: cwd)",
    )
    opencode_parser.add_argument("opencode_arguments", nargs=argparse.REMAINDER, help="passed to opencode (after --)")
    opencode_parser.set_defaults(
        handler=lambda layout, args: launch_opencode(
            layout,
            args.slot_number,
            without_leading_double_dash(args.opencode_arguments),
            workdir=args.workdir,
        )
    )

    agy_parser = slot_actions.add_parser("agy", help="run Antigravity CLI with MCP pointed at the slot")
    agy_parser.add_argument(
        "--workdir",
        default=None,
        help="directory agy runs in and for .agents/mcp_config.json (default: cwd)",
    )
    agy_parser.add_argument("agy_arguments", nargs=argparse.REMAINDER, help="passed to agy (after --)")
    agy_parser.set_defaults(
        handler=lambda layout, args: launch_agy(
            layout,
            args.slot_number,
            without_leading_double_dash(args.agy_arguments),
            workdir=args.workdir,
        )
    )

    list_slots_parser = commands.add_parser("list-slots", help="print the status of every slot (JSON)")
    list_slots_parser.set_defaults(
        handler=lambda layout, args: print_json([slot_status(layout, slot_number) for slot_number in SLOT_NUMBERS])
    )

    add_project_parser = commands.add_parser(
        "add-project", help="print a st-projects.json entry derived from BaselineOf"
    )
    add_project_parser.add_argument("repository", help="path of the git repository")
    add_project_parser.add_argument(
        "--groups", default="default", help="comma-separated Metacello groups (default: default)"
    )
    add_project_parser.add_argument(
        "--branch", default=DEFAULT_BRANCH, help=f"remote branch to snapshot (default: {DEFAULT_BRANCH})"
    )
    add_project_parser.add_argument("--write", action="store_true", help="append the entry to st-projects.json")
    add_project_parser.set_defaults(handler=add_project)

    build_snapshot_parser = commands.add_parser(
        "build-snapshot", help=f"build snapshots/current from each project's origin branch (default: {DEFAULT_BRANCH})"
    )
    build_snapshot_parser.add_argument(
        "--full", action="store_true", help="rebuild from dev-base through the baselines"
    )
    build_snapshot_parser.set_defaults(handler=build_snapshot_from_cli)

    config_parser = commands.add_parser(
        "config",
        help="print the resolved root, ports, and plain-pharo / dev-base locations with their sources as JSON",
    )
    config_parser.set_defaults(handler=lambda layout, args: print_json(resolved_config()), needs_layout=False)

    return parser


def print_json(value):
    print(json.dumps(value, indent=2))


def without_leading_double_dash(arguments):
    """argparse.REMAINDER keeps the `--` separating pds options from agent options."""
    return arguments[1:] if arguments[:1] == ["--"] else arguments


def resolved_config():
    config = nearest_config()
    root = resolved_root(config)
    layout = Layout(root["value"])
    return {
        "root": stringified_setting(root),
        "configFile": str(config["file"]) if config["file"] else None,
        "ports": {
            "devBasePort": standalone_sis_port_setting(config),
            "slotStartPort": slot_start_port_setting(config),
            "buildPort": build_sis_port_setting(config),
        },
        "locations": {
            "plainPharoDir": stringified_setting(layout.plain_dir_setting),
            "devBaseDir": stringified_setting(layout.dev_base_dir_setting),
        },
    }


def stringified_setting(path_setting):
    return {"value": str(path_setting["value"]), "source": path_setting["source"]}


def reset_from_cli(layout, args):
    try:
        result = reset_slot(
            layout,
            args.slot_number,
            ref_specs=args.ref or (),
            load_saved=args.load,
            run_tests=args.test,
            clear_refs=args.clear_refs,
        )
    except SlotTestFailure as failure:
        print_json(failure.result)
        raise
    except SlotOverlayError as error:
        print_json({"slot": args.slot_number, "loaded": False, "error": str(error)})
        raise
    if result is not None:
        print_json(result)


def build_snapshot_from_cli(layout, args):
    try:
        manifest = build_snapshot(layout, full=args.full)
    except SnapshotTestFailure as failure:
        print_json(failure.result)
        raise
    print_json(manifest)


def add_project(layout, args):
    entry = project_entry(args.repository, args.groups.split(","), branch=args.branch)
    print_json(entry)
    if args.write:
        add_project_entry(layout, entry)


def main(argv=None):
    args = build_parser().parse_args(argv)
    try:
        args.handler(Layout.default() if args.needs_layout else None, args)
    except Exception as error:  # noqa: BLE001 - report any failure as a CLI error
        print(f"pds: {error}", file=sys.stderr)
        return 1
    return 0


if __name__ == "__main__":
    sys.exit(main())
