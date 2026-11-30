"""Shared CLI registration and launch sequence for coding agents."""

import argparse

from pds import mcp_config


def without_leading_double_dash(arguments):
    """argparse.REMAINDER keeps the `--` separating pds options from agent options."""
    return arguments[1:] if arguments[:1] == ["--"] else arguments


def register_agent(
    slot_actions,
    *,
    name,
    help,
    workdir_help,
    launch,
    arguments_dest,
    add_arguments=None,
    option_names=(),
):
    """Register `pds slot N <name>` with --workdir, optional extra flags, and remainder arguments.

    `launch` is called when the handler runs. Pass a wrapper that looks up the agent module's
    `launch` at call time so tests can replace that function before `build_parser()`.
    `arguments_dest` is the remainder dest shown in `--help`.
    """
    parser = slot_actions.add_parser(name, help=help)
    parser.add_argument("--workdir", default=None, help=workdir_help)
    if add_arguments is not None:
        add_arguments(parser)
    parser.add_argument(arguments_dest, nargs=argparse.REMAINDER, help=f"passed to {name} (after --)")

    def handler(layout, args):
        options = {option: getattr(args, option) for option in option_names}
        launch(
            layout,
            args.slot_number,
            without_leading_double_dash(getattr(args, arguments_dest)),
            workdir=args.workdir,
            **options,
        )

    parser.set_defaults(handler=handler)
    return parser


def run_agent(layout, slot_number, command, *, workdir=None, prepare=None, chdir=False, preflight=None):
    """Warn, resolve the workdir, optionally prepare and chdir, then exec with the slot's SIS_PORT.

    `command` is an argv list, or a function of the resolved workdir that returns one.
    `os.chdir`, `os.execvp`, and `os.getcwd` go through `pds.mcp_config.os`.
    """
    mcp_config.warn_if_slot_stopped(layout, slot_number)
    if preflight is not None:
        preflight()
    resolved = mcp_config.agent_workdir(workdir)
    if prepare is not None:
        prepare(layout, slot_number, resolved)
    if chdir:
        mcp_config.os.chdir(resolved)
    argv = command(resolved) if callable(command) else command
    mcp_config.exec_with_slot_port(layout, slot_number, argv)
