import json
import subprocess
from datetime import datetime

import pytest

from pds import context_file, mcp_config
from pds.agents.agy import launch as launch_agy
from pds.agents.claude import launch as launch_claude
from pds.agents.codex import launch as launch_codex
from pds.agents.cursor_agent import launch as launch_cursor_agent
from pds.agents.grok import launch as launch_grok
from pds.agents.opencode import launch as launch_opencode
from pds.agents.pi import launch as launch_pi
from pds.context_file import (
    CONTEXT_FILE_NAME,
    exclude_from_git,
    record_pds_context,
    write_pds_context,
)


def git_init(directory):
    subprocess.run(["git", "init", "-q", str(directory)], check=True)


def read_context(workdir):
    return json.loads((workdir / CONTEXT_FILE_NAME).read_text())


def test_context_file_name_uses_a_hyphen():
    assert CONTEXT_FILE_NAME == "pds-context.json"


def test_write_pds_context_records_agent_slot_root_port_and_time(tmp_path):
    workdir = tmp_path / "Stick"
    workdir.mkdir()

    write_pds_context(workdir, agent="cursor-agent", slot_number=1, pds_root=tmp_path / "pds", sis_port=8087)

    context = read_context(workdir)
    assert list(context) == ["agent", "slot", "pdsRoot", "sisPort", "updatedAt"]
    assert context["agent"] == "cursor-agent"
    assert context["slot"] == "slot1"
    assert context["pdsRoot"] == str((tmp_path / "pds").resolve())
    assert context["sisPort"] == 8087
    updated_at = datetime.fromisoformat(context["updatedAt"])
    assert updated_at.utcoffset() is not None
    assert updated_at.microsecond == 0


def test_write_pds_context_overwrites_an_existing_file(tmp_path):
    (tmp_path / CONTEXT_FILE_NAME).write_text('{"agent": "old"}')

    write_pds_context(tmp_path, agent="claude", slot_number=3, pds_root=tmp_path, sis_port=8089)

    assert read_context(tmp_path)["agent"] == "claude"
    assert read_context(tmp_path)["slot"] == "slot3"


def test_write_pds_context_refuses_a_symlink_resolving_outside_the_workdir(tmp_path):
    workdir = tmp_path / "repo"
    workdir.mkdir()
    outside = tmp_path / "outside.json"
    outside.write_text("keep")
    (workdir / CONTEXT_FILE_NAME).symlink_to(outside)

    with pytest.raises(ValueError, match="outside the workdir"):
        write_pds_context(workdir, agent="claude", slot_number=1, pds_root=tmp_path, sis_port=8087)

    assert outside.read_text() == "keep"


def test_exclude_from_git_appends_the_file_name_once(tmp_path):
    git_init(tmp_path)

    exclude_from_git(tmp_path)
    exclude_from_git(tmp_path)

    lines = (tmp_path / ".git" / "info" / "exclude").read_text().splitlines()
    assert lines.count(CONTEXT_FILE_NAME) == 1


def test_exclude_from_git_creates_a_missing_exclude_file_and_works_from_a_subdirectory(tmp_path):
    git_init(tmp_path)
    (tmp_path / ".git" / "info" / "exclude").unlink()
    subdirectory = tmp_path / "sub" / "dir"
    subdirectory.mkdir(parents=True)

    exclude_from_git(subdirectory)

    assert (tmp_path / ".git" / "info" / "exclude").read_text() == CONTEXT_FILE_NAME + "\n"
    (subdirectory / CONTEXT_FILE_NAME).write_text("{}")
    status = subprocess.run(
        ["git", "-C", str(tmp_path), "status", "--porcelain", "--untracked-files=all"],
        check=True,
        capture_output=True,
        text=True,
    ).stdout
    assert CONTEXT_FILE_NAME not in status


def test_exclude_from_git_keeps_existing_lines_without_a_trailing_newline(tmp_path):
    git_init(tmp_path)
    (tmp_path / ".git" / "info" / "exclude").write_text("*.log")

    exclude_from_git(tmp_path)

    assert (tmp_path / ".git" / "info" / "exclude").read_text() == f"*.log\n{CONTEXT_FILE_NAME}\n"


def test_exclude_from_git_ignores_lines_that_only_contain_the_name(tmp_path):
    git_init(tmp_path)
    exclude = tmp_path / ".git" / "info" / "exclude"
    exclude.write_text(f"# {CONTEXT_FILE_NAME} is written by pds\n{CONTEXT_FILE_NAME}.old\n")

    exclude_from_git(tmp_path)

    assert exclude.read_text().splitlines()[-1] == CONTEXT_FILE_NAME


def test_exclude_from_git_treats_a_line_with_trailing_spaces_as_already_excluded(tmp_path):
    git_init(tmp_path)
    exclude = tmp_path / ".git" / "info" / "exclude"
    exclude.write_text(f"{CONTEXT_FILE_NAME}  \n")

    exclude_from_git(tmp_path)

    assert exclude.read_text() == f"{CONTEXT_FILE_NAME}  \n"


def test_exclude_from_git_does_nothing_outside_a_git_repository(tmp_path, monkeypatch):
    monkeypatch.setenv("GIT_CEILING_DIRECTORIES", str(tmp_path.parent))

    exclude_from_git(tmp_path)

    assert list(tmp_path.iterdir()) == []


def test_exclude_from_git_does_nothing_without_git(tmp_path, monkeypatch):
    def missing_git(*args, **kwargs):
        raise FileNotFoundError("git")

    monkeypatch.setattr(context_file.subprocess, "run", missing_git)

    exclude_from_git(tmp_path)


def test_record_pds_context_writes_and_excludes_silently(layout, tmp_path, capsys):
    workdir = tmp_path / "repo"
    workdir.mkdir()
    git_init(workdir)

    record_pds_context(layout, 2, "codex", workdir)

    assert read_context(workdir)["sisPort"] == 8088
    assert read_context(workdir)["pdsRoot"] == str(layout.root.resolve())
    assert CONTEXT_FILE_NAME in (workdir / ".git" / "info" / "exclude").read_text()
    assert capsys.readouterr().err == ""


def test_record_pds_context_uses_the_ports_file_sis_port(layout, tmp_path):
    (layout.slots_dir / "slot2").mkdir(parents=True)
    (layout.slots_dir / "slot2" / "ports.json").write_text('{"sis": 8188}')
    workdir = tmp_path / "repo"
    workdir.mkdir()

    record_pds_context(layout, 2, "claude", workdir)

    assert read_context(workdir)["sisPort"] == 8188


def test_record_pds_context_warns_instead_of_failing_on_a_symlink(layout, tmp_path, capsys):
    workdir = tmp_path / "repo"
    workdir.mkdir()
    outside = tmp_path / "outside.json"
    outside.write_text("keep")
    (workdir / CONTEXT_FILE_NAME).symlink_to(outside)

    record_pds_context(layout, 1, "claude", workdir)

    assert outside.read_text() == "keep"
    assert "pds: warning: could not write" in capsys.readouterr().err


def test_record_pds_context_warns_instead_of_failing_when_not_writable(layout, tmp_path, capsys, monkeypatch):
    def unwritable(*args, **kwargs):
        raise PermissionError("read-only")

    monkeypatch.setattr(context_file, "write_pds_context", unwritable)

    record_pds_context(layout, 1, "claude", tmp_path)

    assert "pds: warning: could not write" in capsys.readouterr().err


@pytest.mark.parametrize(
    ("launch", "agent"),
    [
        (launch_claude, "claude"),
        (launch_codex, "codex"),
        (launch_cursor_agent, "cursor-agent"),
        (launch_opencode, "opencode"),
        (launch_agy, "agy"),
        (launch_pi, "pi"),
        (launch_grok, "grok"),
    ],
)
def test_every_agent_launch_writes_the_context_file_before_exec(layout, tmp_path, monkeypatch, launch, agent):
    workdir = tmp_path / "Stick"
    workdir.mkdir()
    seen_at_exec = []
    monkeypatch.setattr(
        mcp_config.os,
        "execvp",
        lambda program, command: seen_at_exec.append((workdir / CONTEXT_FILE_NAME).exists()),
    )
    monkeypatch.setattr(mcp_config.os, "chdir", lambda path: None)

    launch(layout, 2, [], workdir=workdir)

    assert seen_at_exec == [True]
    assert read_context(workdir)["agent"] == agent
    assert read_context(workdir)["slot"] == "slot2"


def test_agent_launch_still_execs_when_the_context_file_cannot_be_written(layout, tmp_path, monkeypatch, capsys):
    executed = []
    monkeypatch.setattr(context_file, "write_pds_context", lambda *args, **kwargs: (_ for _ in ()).throw(OSError()))
    monkeypatch.setattr(mcp_config.os, "execvp", lambda program, command: executed.append(command))
    monkeypatch.setattr(mcp_config.os, "chdir", lambda path: None)

    launch_codex(layout, 1, [], workdir=tmp_path)

    assert executed[0][0] == "codex"
    assert "pds: warning: could not write" in capsys.readouterr().err
