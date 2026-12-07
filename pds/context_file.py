"""`pds-context.json`: a hint, left in an agent's workdir, of which pds slot it worked against.

`pds slot N <agent>` writes it before launching the agent so that anyone looking at
the workdir later (another agent, a reviewer) can find the pds root, the slot, and
its SIS port. It is overwritten on every launch and never deleted, so it may be
stale: readers treat it as a hint, not as proof that the slot is running.
"""

import json
import subprocess
import sys
from datetime import datetime
from pathlib import Path

from pds.slot import slot_ports

CONTEXT_FILE_NAME = "pds-context.json"


def write_pds_context(workdir, *, agent, slot_number, pds_root, sis_port):
    """Write workdir/pds-context.json, refusing a symlink that resolves outside the workdir."""
    workdir = Path(workdir).resolve()
    path = workdir / CONTEXT_FILE_NAME
    if not path.resolve().is_relative_to(workdir):
        raise ValueError(f"{path}: a symlink resolves it outside the workdir")
    context = {
        "agent": agent,
        "slot": f"slot{slot_number}",
        "pdsRoot": str(Path(pds_root).resolve()),
        "sisPort": sis_port,
        "updatedAt": datetime.now().astimezone().replace(microsecond=0).isoformat(),
    }
    path.write_text(json.dumps(context, indent=2) + "\n")
    return path


def exclude_from_git(workdir):
    """Add pds-context.json to the repository's info/exclude when workdir is inside a git repository.

    Does nothing outside a repository or without git. A file git already tracks
    stays tracked (exclude does not apply to it).
    """
    try:
        result = subprocess.run(
            ["git", "-C", str(workdir), "rev-parse", "--git-path", "info/exclude"],
            check=False,
            capture_output=True,
            text=True,
        )
    except FileNotFoundError:
        return
    if result.returncode != 0:
        return
    exclude_file = Path(workdir) / result.stdout.strip()
    existing = exclude_file.read_text() if exclude_file.exists() else ""
    # Whole-line match; git ignores trailing spaces in exclude patterns.
    if any(line.rstrip() == CONTEXT_FILE_NAME for line in existing.splitlines()):
        return
    exclude_file.parent.mkdir(parents=True, exist_ok=True)
    separator = "" if existing == "" or existing.endswith("\n") else "\n"
    exclude_file.write_text(f"{existing}{separator}{CONTEXT_FILE_NAME}\n")


def record_pds_context(layout, slot_number, agent, workdir):
    """Write pds-context.json and git-exclude it; on failure warn and let the agent start anyway."""
    try:
        write_pds_context(
            workdir,
            agent=agent,
            slot_number=slot_number,
            pds_root=layout.root,
            sis_port=slot_ports(layout, slot_number)["sis"],
        )
        exclude_from_git(workdir)
    except (OSError, ValueError) as error:
        print(f"pds: warning: could not write {CONTEXT_FILE_NAME} in {workdir}: {error}", file=sys.stderr)
