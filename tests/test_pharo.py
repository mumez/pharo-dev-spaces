import json
import socket
import subprocess

import pytest

from pds import pharo
from pds.pharo import (
    PharoRunError,
    PortInUseError,
    build_sis_port,
    build_sis_port_setting,
    ensure_pharo_ports_available,
    launch_pharo_ui,
    pharo_command,
    pharo_environment,
    pharo_ui_command,
    run_pharo,
    script_command,
    standalone_sis_port,
    standalone_sis_port_setting,
)


def test_pharo_command_runs_script_headless_and_quits(layout, tmp_path):
    image = tmp_path / "x" / "Pharo.image"
    script = tmp_path / "s.st"

    command = script_command(layout, image, script)

    assert command == [str(layout.plain_dir / "pharo"), str(image), "st", "--quit", str(script)]


def test_pharo_command_saves_when_requested(layout, tmp_path):
    command = script_command(layout, tmp_path / "Pharo.image", tmp_path / "s.st", save=True)

    assert command[2:5] == ["st", "--save", "--quit"]


def test_pharo_command_leaves_save_and_quit_to_script_when_save_is_none(layout, tmp_path):
    command = script_command(layout, tmp_path / "Pharo.image", tmp_path / "s.st", save=None)

    assert command[2:] == ["st", str(tmp_path / "s.st")]


def test_pharo_ui_command_uses_gui_launcher(layout, tmp_path):
    image = tmp_path / "Pharo.image"

    command = pharo_ui_command(layout, image)

    assert command == [str(layout.plain_dir / "pharo-ui"), str(image)]


def test_pharo_command_runs_external_vm_headless(layout, tmp_path, monkeypatch):
    monkeypatch.setenv("PDS_PHARO_VM", "/opt/pharo/bin/pharo")
    image = tmp_path / "Pharo.image"

    command = pharo_command(layout, image, "eval", "1")

    assert command == ["/opt/pharo/bin/pharo", "--headless", str(image), "eval", "1"]


def test_pharo_ui_command_runs_external_vm_with_gui(layout, tmp_path, monkeypatch):
    monkeypatch.setenv("PDS_PHARO_VM", "/opt/pharo/bin/pharo")
    image = tmp_path / "Pharo.image"

    command = pharo_ui_command(layout, image)

    assert command == ["/opt/pharo/bin/pharo", str(image)]


def test_empty_external_vm_setting_keeps_plain_pharo_vm(layout, tmp_path, monkeypatch):
    monkeypatch.setenv("PDS_PHARO_VM", "")

    command = pharo_command(layout, tmp_path / "Pharo.image")

    assert command[0] == str(layout.plain_dir / "pharo")


def test_launch_pharo_ui_execs_with_sis_port(layout, tmp_path, monkeypatch):
    calls = []
    monkeypatch.setattr(pharo.os, "execvpe", lambda path, args, env: calls.append((path, args, env)))

    launch_pharo_ui(layout, tmp_path / "Pharo.image", 8086)

    path, args, env = calls[0]
    assert path.endswith("pharo-ui")
    assert args == [str(layout.plain_dir / "pharo-ui"), str(tmp_path / "Pharo.image")]
    assert env["PHARO_SIS_PORT"] == "8086"


def test_run_pharo_passes_sis_port_and_timeout(layout, tmp_path, monkeypatch):
    calls = []

    def fake_run(command, **kwargs):
        calls.append(kwargs)
        return subprocess.CompletedProcess(command, 0)

    monkeypatch.setattr(subprocess, "run", fake_run)

    run_pharo(layout, tmp_path / "Pharo.image", tmp_path / "s.st", port=8090, timeout=30)

    assert calls[0]["env"]["PHARO_SIS_PORT"] == "8090"
    assert calls[0]["timeout"] == 30


def test_ripple_port_follows_sis_port_and_overrides_the_shell(monkeypatch):
    monkeypatch.setenv("PHARO_RIPPLE_PORT", "8888")

    assert pharo_environment(8087)["PHARO_RIPPLE_PORT"] == "9087"


def test_run_pharo_raises_on_nonzero_exit(layout, tmp_path, monkeypatch):
    monkeypatch.setattr(subprocess, "run", lambda command, **kw: subprocess.CompletedProcess(command, 1))

    with pytest.raises(PharoRunError, match="exit code 1"):
        run_pharo(layout, tmp_path / "Pharo.image", tmp_path / "s.st", port=8090, timeout=30)


def test_run_pharo_raises_on_timeout(layout, tmp_path, monkeypatch):
    def fake_run(command, **kwargs):
        raise subprocess.TimeoutExpired(command, kwargs["timeout"])

    monkeypatch.setattr(subprocess, "run", fake_run)

    with pytest.raises(PharoRunError, match="timed out"):
        run_pharo(layout, tmp_path / "Pharo.image", tmp_path / "s.st", port=8090, timeout=30)


@pytest.mark.pharo
def test_run_pharo_executes_script_in_real_image(pharo_layout, tmp_path):
    image_dir = tmp_path / "image"
    image_dir.mkdir()
    for name in ("Pharo.image", "Pharo.changes"):
        (image_dir / name).write_bytes((pharo_layout.plain_dir / name).read_bytes())
    result_file = tmp_path / "result.json"
    script = tmp_path / "probe.st"
    script.write_text(
        f"'{result_file}' asFileReference writeStreamDo: [ :s | s nextPutAll: "
        '\'{"answer": \', (1 + 1) printString, \', "port": "\', '
        "(OSEnvironment current at: 'PHARO_SIS_PORT'), '\"}' ]."
    )

    run_pharo(pharo_layout, image_dir / "Pharo.image", script, port=8123, timeout=120)

    assert json.loads(result_file.read_text()) == {"answer": 2, "port": "8123"}


def listening_socket():
    listener = socket.socket()
    listener.bind(("0.0.0.0", 0))
    listener.listen()
    return listener


def test_free_sis_and_ripple_ports_pass_the_check():
    with listening_socket() as probe:
        free_port = probe.getsockname()[1]
    if free_port + pharo.RIPPLE_PORT_OFFSET_FROM_SIS > 65535:
        pytest.skip("ephemeral port too high to derive a Ripple port")

    ensure_pharo_ports_available(pharo_environment(free_port))


def test_occupied_sis_port_is_reported_with_its_role():
    with listening_socket() as listener:
        occupied_port = listener.getsockname()[1]

        with pytest.raises(PortInUseError, match=f"SIS port {occupied_port}"):
            ensure_pharo_ports_available(pharo_environment(occupied_port))


def test_occupied_ripple_port_is_reported_with_its_role():
    with listening_socket() as sis_probe:
        free_sis_port = sis_probe.getsockname()[1]
    with listening_socket() as listener:
        occupied_port = listener.getsockname()[1]

        with pytest.raises(PortInUseError, match=f"Ripple port {occupied_port}"):
            ensure_pharo_ports_available(pharo_environment(free_sis_port, ripple_port=occupied_port))


def test_ripple_port_can_be_set_apart_from_sis_port():
    environment = pharo_environment(8089, ripple_port=9189)

    assert environment["PHARO_SIS_PORT"] == "8089"
    assert environment["PHARO_RIPPLE_PORT"] == "9189"


def test_standalone_and_build_ports_default_to_8086_and_8096():
    assert standalone_sis_port() == 8086
    assert build_sis_port() == 8096


def test_standalone_and_build_ports_come_from_environment(monkeypatch):
    monkeypatch.setenv("PDS_DEV_BASE_PORT", "18086")
    monkeypatch.setenv("PDS_BUILD_PORT", "18096")

    assert standalone_sis_port() == 18086
    assert build_sis_port() == 18096


@pytest.mark.parametrize("value", ["abc", "0", "64536"])
def test_invalid_port_in_environment_is_rejected(monkeypatch, value):
    monkeypatch.setenv("PDS_BUILD_PORT", value)

    with pytest.raises(ValueError, match="PDS_BUILD_PORT"):
        build_sis_port()


def test_highest_port_in_environment_still_leaves_room_for_ripple(monkeypatch):
    monkeypatch.setenv("PDS_DEV_BASE_PORT", "64535")

    assert pharo_environment(standalone_sis_port())["PHARO_RIPPLE_PORT"] == "65535"


def test_standalone_and_build_ports_come_from_pds_json(write_pds_json):
    write_pds_json({"devBasePort": 2001, "buildPort": 2010})

    assert standalone_sis_port_setting() == {"value": 2001, "source": "pds.json"}
    assert build_sis_port_setting() == {"value": 2010, "source": "pds.json"}


def test_port_environment_variable_beats_pds_json(write_pds_json, monkeypatch):
    write_pds_json({"buildPort": 2010})
    monkeypatch.setenv("PDS_BUILD_PORT", "18096")

    assert build_sis_port_setting() == {"value": 18096, "source": "env:PDS_BUILD_PORT"}


def test_port_missing_from_pds_json_uses_the_default(write_pds_json):
    write_pds_json({"buildPort": 2010})

    assert standalone_sis_port_setting() == {"value": 8086, "source": "default"}


@pytest.mark.parametrize("value", ["2010", 0, 64536, True])
def test_invalid_port_in_pds_json_is_rejected(write_pds_json, value):
    write_pds_json({"buildPort": value})

    with pytest.raises(ValueError, match="pds.json: ports.buildPort"):
        build_sis_port()
