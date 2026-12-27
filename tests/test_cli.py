import json

import pytest

from pds import cli, config
from pds.agents import agy, claude, codex, cursor_agent, grok, opencode, pi
from pds.cli import build_parser
from pds.snapshot import SnapshotTestFailure
from tests.test_baseline import SAMPLE_REPOSITORY
from tests.test_locations import write_locations


def test_slot_number_comes_before_the_slot_action():
    args = build_parser().parse_args(["slot", "2", "up"])

    assert (args.slot_number, args.slot_action) == (2, "up")


def test_slot_claude_passes_arguments_after_double_dash_to_claude(monkeypatch):
    launches = []
    monkeypatch.setattr(
        claude,
        "launch",
        lambda layout, slot_number, arguments, workdir=None: launches.append((slot_number, arguments, workdir)),
    )
    args = build_parser().parse_args(["slot", "1", "claude", "--", "-p", "/st-eval Smalltalk version"])

    args.handler(None, args)

    assert launches == [(1, ["-p", "/st-eval Smalltalk version"], None)]


def test_slot_claude_passes_workdir(monkeypatch):
    launches = []
    monkeypatch.setattr(
        claude,
        "launch",
        lambda layout, slot_number, arguments, workdir=None: launches.append((slot_number, arguments, workdir)),
    )
    args = build_parser().parse_args(["slot", "2", "claude", "--workdir", "./repos/Stick", "--", "-p", "fix Stick"])

    args.handler(None, args)

    assert launches == [(2, ["-p", "fix Stick"], "./repos/Stick")]


def test_slot_cursor_agent_passes_arguments_after_double_dash(monkeypatch):
    launches = []
    monkeypatch.setattr(
        cursor_agent,
        "launch",
        lambda layout, slot_number, arguments, workdir=None, approve_mcps=False: launches.append(
            (slot_number, arguments, workdir, approve_mcps)
        ),
    )
    args = build_parser().parse_args(["slot", "2", "cursor-agent", "--", "-p", "/st-eval Smalltalk version"])

    args.handler(None, args)

    assert launches == [(2, ["-p", "/st-eval Smalltalk version"], None, False)]


def test_slot_cursor_agent_passes_workdir_and_approve_mcps(monkeypatch):
    launches = []
    monkeypatch.setattr(
        cursor_agent,
        "launch",
        lambda layout, slot_number, arguments, workdir=None, approve_mcps=False: launches.append(
            (slot_number, arguments, workdir, approve_mcps)
        ),
    )
    args = build_parser().parse_args(
        [
            "slot",
            "2",
            "cursor-agent",
            "--workdir",
            "./repos/Stick",
            "--approve-mcps",
            "--",
            "-p",
            "fix Stick",
        ]
    )

    args.handler(None, args)

    assert launches == [(2, ["-p", "fix Stick"], "./repos/Stick", True)]


def test_slot_opencode_passes_arguments_after_double_dash(monkeypatch):
    launches = []
    monkeypatch.setattr(
        opencode,
        "launch",
        lambda layout, slot_number, arguments, workdir=None: launches.append((slot_number, arguments, workdir)),
    )
    args = build_parser().parse_args(["slot", "2", "opencode", "--", "--prompt", "/st-eval Smalltalk version"])

    args.handler(None, args)

    assert launches == [(2, ["--prompt", "/st-eval Smalltalk version"], None)]


def test_slot_opencode_passes_workdir(monkeypatch):
    launches = []
    monkeypatch.setattr(
        opencode,
        "launch",
        lambda layout, slot_number, arguments, workdir=None: launches.append((slot_number, arguments, workdir)),
    )
    args = build_parser().parse_args(
        ["slot", "2", "opencode", "--workdir", "./repos/Stick", "--", "--prompt", "fix Stick"]
    )

    args.handler(None, args)

    assert launches == [(2, ["--prompt", "fix Stick"], "./repos/Stick")]


def test_slot_agy_passes_arguments_after_double_dash(monkeypatch):
    launches = []
    monkeypatch.setattr(
        agy,
        "launch",
        lambda layout, slot_number, arguments, workdir=None: launches.append((slot_number, arguments, workdir)),
    )
    args = build_parser().parse_args(["slot", "2", "agy", "--", "-p", "/st-eval Smalltalk version"])

    args.handler(None, args)

    assert launches == [(2, ["-p", "/st-eval Smalltalk version"], None)]


def test_slot_agy_passes_workdir(monkeypatch):
    launches = []
    monkeypatch.setattr(
        agy,
        "launch",
        lambda layout, slot_number, arguments, workdir=None: launches.append((slot_number, arguments, workdir)),
    )
    args = build_parser().parse_args(["slot", "2", "agy", "--workdir", "./repos/Stick", "--", "-p", "fix Stick"])

    args.handler(None, args)

    assert launches == [(2, ["-p", "fix Stick"], "./repos/Stick")]


def test_slot_pi_passes_arguments_after_double_dash(monkeypatch):
    launches = []
    monkeypatch.setattr(
        pi,
        "launch",
        lambda layout, slot_number, arguments, workdir=None: launches.append((slot_number, arguments, workdir)),
    )
    args = build_parser().parse_args(["slot", "1", "pi", "--", "-p", "/st-eval Smalltalk version"])

    args.handler(None, args)

    assert launches == [(1, ["-p", "/st-eval Smalltalk version"], None)]


def test_slot_pi_passes_workdir(monkeypatch):
    launches = []
    monkeypatch.setattr(
        pi,
        "launch",
        lambda layout, slot_number, arguments, workdir=None: launches.append((slot_number, arguments, workdir)),
    )
    args = build_parser().parse_args(["slot", "1", "pi", "--workdir", "./repos/Stick", "--", "-p", "fix Stick"])

    args.handler(None, args)

    assert launches == [(1, ["-p", "fix Stick"], "./repos/Stick")]


def test_slot_grok_passes_arguments_after_double_dash(monkeypatch):
    launches = []
    monkeypatch.setattr(
        grok,
        "launch",
        lambda layout, slot_number, arguments, workdir=None: launches.append((slot_number, arguments, workdir)),
    )
    args = build_parser().parse_args(["slot", "1", "grok", "--", "-p", "/st-eval Smalltalk version"])

    args.handler(None, args)

    assert launches == [(1, ["-p", "/st-eval Smalltalk version"], None)]


def test_slot_grok_passes_workdir(monkeypatch):
    launches = []
    monkeypatch.setattr(
        grok,
        "launch",
        lambda layout, slot_number, arguments, workdir=None: launches.append((slot_number, arguments, workdir)),
    )
    args = build_parser().parse_args(["slot", "1", "grok", "--workdir", "./repos/Stick", "--", "-p", "fix Stick"])

    args.handler(None, args)

    assert launches == [(1, ["-p", "fix Stick"], "./repos/Stick")]


def test_slot_codex_passes_arguments_after_double_dash(monkeypatch):
    launches = []
    monkeypatch.setattr(
        codex,
        "launch",
        lambda layout, slot_number, arguments, workdir=None: launches.append((slot_number, arguments, workdir)),
    )
    args = build_parser().parse_args(["slot", "1", "codex", "--", "-p", "fix tests"])

    args.handler(None, args)

    assert launches == [(1, ["-p", "fix tests"], None)]


def test_slot_number_outside_fixed_slots_is_rejected():
    with pytest.raises(SystemExit):
        build_parser().parse_args(["slot", "6", "up"])


def test_slot_gui_agentic_browser_flag_opens_it_on_start(monkeypatch):
    launches = []
    monkeypatch.setattr(
        cli,
        "start_slot",
        lambda layout, slot_number, gui=False, open_agentic_browser=False: launches.append(
            (slot_number, gui, open_agentic_browser)
        ),
    )
    args = build_parser().parse_args(["slot", "2", "gui", "--agentic-browser"])

    args.handler(None, args)

    assert launches == [(2, True, True)]


def test_slot_gui_without_the_flag_does_not_open_agentic_browser(monkeypatch):
    launches = []
    monkeypatch.setattr(
        cli,
        "start_slot",
        lambda layout, slot_number, gui=False, open_agentic_browser=False: launches.append(
            (slot_number, gui, open_agentic_browser)
        ),
    )
    args = build_parser().parse_args(["slot", "2", "gui"])

    args.handler(None, args)

    assert launches == [(2, True, False)]


def test_slot_up_rejects_the_agentic_browser_flag():
    with pytest.raises(SystemExit) as caught:
        build_parser().parse_args(["slot", "2", "up", "--agentic-browser"])

    assert caught.value.code != 0


def command_help(capsys, *argv):
    with pytest.raises(SystemExit) as caught:
        build_parser().parse_args(list(argv))
    assert caught.value.code == 0
    return " ".join(capsys.readouterr().out.split())


def write_slot_ports(root, slot_number, overrides):
    slot_directory = root / "pds-root" / "slots" / f"slot{slot_number}"
    slot_directory.mkdir(parents=True)
    (slot_directory / "ports.json").write_text(json.dumps(overrides))


def test_slot_up_help_names_the_default_sis_port(write_pds_json, capsys):
    write_pds_json()

    slot_1 = command_help(capsys, "slot", "1", "--help")
    assert "(8087)" in slot_1
    assert "(8087+N-1)" not in slot_1
    assert "(8091)" in command_help(capsys, "slot", "5", "--help")
    assert "(8087+N-1)" in command_help(capsys, "slot", "--help")
    assert "(8087)" in command_help(capsys, "slot", "1", "up", "--help")


def test_slot_up_help_uses_slot_start_port_from_pds_json(write_pds_json, capsys):
    write_pds_json({"slotStartPort": 2002})

    assert "(2003)" in command_help(capsys, "slot", "2", "--help")
    assert "(2002+N-1)" in command_help(capsys, "slot", "--help")


def test_slot_up_help_prefers_the_environment_over_pds_json(write_pds_json, monkeypatch, capsys):
    write_pds_json({"slotStartPort": 2002})
    monkeypatch.setenv("PDS_SLOT_START_PORT", "18087")

    assert "(18087)" in command_help(capsys, "slot", "1", "--help")
    assert "(18087+N-1)" in command_help(capsys, "slot", "--help")


def test_slot_up_help_uses_the_ports_file_sis_port(write_pds_json, tmp_path, capsys):
    write_pds_json({"slotStartPort": 2002})
    write_slot_ports(tmp_path, 2, {"sis": 8188})

    assert "(8188)" in command_help(capsys, "slot", "2", "--help")
    assert "(8188)" in command_help(capsys, "slot", "2", "up", "--help")
    assert "8188" not in command_help(capsys, "slot", "--help")


def test_slot_up_help_keeps_the_computed_sis_port_when_only_ripple_is_overridden(write_pds_json, tmp_path, capsys):
    write_pds_json({"slotStartPort": 2002})
    write_slot_ports(tmp_path, 2, {"ripple": 9189})

    assert "(2003)" in command_help(capsys, "slot", "2", "--help")


def test_slot_up_help_falls_back_when_the_slot_start_port_is_invalid(write_pds_json, capsys):
    write_pds_json({"slotStartPort": 64532})

    listed = command_help(capsys, "slot", "2", "--help")
    assert "(default 8086+N)" in listed
    assert "stop the slot" in listed
    assert "(default 8086+N)" in command_help(capsys, "slot", "--help")


def test_slot_up_help_falls_back_when_the_ports_file_is_broken(write_pds_json, tmp_path, capsys):
    write_pds_json()
    slot_directory = tmp_path / "pds-root" / "slots" / "slot2"
    slot_directory.mkdir(parents=True)
    (slot_directory / "ports.json").write_text("{")

    listed = command_help(capsys, "slot", "2", "--help")
    assert "(default 8086+N)" in listed
    assert "stop the slot" in listed
    assert "(default 8086+N)" in command_help(capsys, "slot", "2", "up", "--help")
    assert "(8087+N-1)" in command_help(capsys, "slot", "--help")


def test_slot_up_help_falls_back_when_the_ports_file_has_an_unknown_key(write_pds_json, tmp_path, capsys):
    write_pds_json()
    write_slot_ports(tmp_path, 2, {"sisPort": 8187})

    assert "(default 8086+N)" in command_help(capsys, "slot", "2", "--help")


def run_cli(layout, monkeypatch, capsys, *argv):
    monkeypatch.setattr(cli.Layout, "default", classmethod(lambda cls: layout))
    assert cli.main(list(argv)) == 0
    return json.loads(capsys.readouterr().out)


def test_slot_status_prints_one_slot_as_json(layout, monkeypatch, capsys):
    assert run_cli(layout, monkeypatch, capsys, "slot", "1", "status")["slot"] == 1


def test_list_slots_prints_every_slot_as_json(layout, monkeypatch, capsys):
    statuses = run_cli(layout, monkeypatch, capsys, "list-slots")

    assert [(status["slot"], status["running"]) for status in statuses] == [
        (slot_number, False) for slot_number in (1, 2, 3, 4, 5)
    ]


def test_add_project_omits_default_branch(layout, monkeypatch, capsys):
    entry = run_cli(layout, monkeypatch, capsys, "add-project", str(SAMPLE_REPOSITORY))

    assert "branch" not in entry
    assert entry["baseline"] == "Sample"


def test_add_project_writes_requested_branch(layout, monkeypatch, capsys):
    entry = run_cli(layout, monkeypatch, capsys, "add-project", str(SAMPLE_REPOSITORY), "--branch", "main", "--write")

    assert entry["branch"] == "main"
    assert json.loads(layout.projects_file.read_text())[0]["branch"] == "main"


def test_config_prints_resolved_root_and_ports_with_their_sources(write_pds_json, tmp_path, monkeypatch, capsys):
    config_file = write_pds_json({"devBasePort": 2001, "buildPort": 2010})
    monkeypatch.setenv("PDS_BUILD_PORT", "18096")

    assert cli.main(["config"]) == 0

    assert json.loads(capsys.readouterr().out) == {
        "root": {"value": str(tmp_path / "pds-root"), "source": f"pds.json:{config_file}"},
        "configFile": str(config_file),
        "ports": {
            "devBasePort": {"value": 2001, "source": "pds.json"},
            "slotStartPort": {"value": 8087, "source": "default"},
            "buildPort": {"value": 18096, "source": "env:PDS_BUILD_PORT"},
        },
        "locations": {
            "plainPharoDir": {"value": str(tmp_path / "pds-root" / "plain-pharo"), "source": "default"},
            "devBaseDir": {"value": str(tmp_path / "pds-root" / "dev-base"), "source": "default"},
        },
        "pharoVm": {"value": str(tmp_path / "pds-root" / "plain-pharo" / "pharo"), "source": "default"},
    }


def test_config_prints_external_pharo_vm_from_the_environment(write_pds_json, monkeypatch, capsys):
    write_pds_json()
    monkeypatch.setenv("PDS_PHARO_VM", "/opt/pharo/bin/pharo")

    assert cli.main(["config"]) == 0

    assert json.loads(capsys.readouterr().out)["pharoVm"] == {
        "value": "/opt/pharo/bin/pharo",
        "source": "env:PDS_PHARO_VM",
    }


def test_config_prints_locations_from_pds_locations_json(write_pds_json, tmp_path, capsys):
    write_pds_json()
    (tmp_path / "global").mkdir()
    locations_file = write_locations(tmp_path / "pds-root", {"devBasePds": "../global"})

    assert cli.main(["config"]) == 0

    assert json.loads(capsys.readouterr().out)["locations"] == {
        "plainPharoDir": {"value": str(tmp_path / "pds-root" / "plain-pharo"), "source": "default"},
        "devBaseDir": {
            "value": str(tmp_path / "global" / "dev-base"),
            "source": f"pds-locations.json:{locations_file}",
        },
    }


def test_config_fails_on_invalid_pds_locations_json(write_pds_json, tmp_path, capsys):
    write_pds_json()
    write_locations(tmp_path / "pds-root", {"devBasePds": "missing"})

    assert cli.main(["config"]) == 1

    assert "pds: " in capsys.readouterr().err


def test_config_without_pds_json_has_no_config_file(tmp_path, monkeypatch, capsys):
    monkeypatch.chdir(tmp_path)

    assert cli.main(["config"]) == 0

    assert json.loads(capsys.readouterr().out)["configFile"] is None


def test_config_loads_pds_json_once(write_pds_json, monkeypatch, capsys):
    write_pds_json({"devBasePort": 2001})
    loaded_files = []
    original_load_config = config.load_config
    monkeypatch.setattr(config, "load_config", lambda path: loaded_files.append(path) or original_load_config(path))

    assert cli.main(["config"]) == 0

    assert len(loaded_files) == 1


MANIFEST = {"date": "2026-10-13", "mode": "full", "tests": {"run": 1, "passed": 1, "failures": [], "errors": []}}


def test_build_snapshot_prints_manifest_as_json(layout, monkeypatch, capsys):
    monkeypatch.setattr(cli, "build_snapshot", lambda layout, full=False: MANIFEST)

    assert run_cli(layout, monkeypatch, capsys, "build-snapshot", "--full") == MANIFEST


def test_build_snapshot_prints_manifest_before_failing_on_test_failures(layout, monkeypatch, capsys):
    failed = {**MANIFEST, "tests": {"run": 1, "passed": 0, "failures": ["FooTest>>#testA"], "errors": []}}

    def fail(layout, full=False):
        raise SnapshotTestFailure(failed)

    monkeypatch.setattr(cli, "build_snapshot", fail)
    monkeypatch.setattr(cli.Layout, "default", classmethod(lambda cls: layout))

    assert cli.main(["build-snapshot"]) == 1
    output = capsys.readouterr()
    assert json.loads(output.out) == failed
    assert "1 of 1 tests failed" in output.err
