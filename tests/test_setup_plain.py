import subprocess

import pytest

from pds.layout import Layout
from pds.setup_plain import setup_plain
from tests.test_locations import write_locations


def test_setup_plain_downloads_requested_version_into_plain_dir(layout, monkeypatch):
    calls = []

    def fake_run(command, **kwargs):
        calls.append((command, kwargs))
        return subprocess.CompletedProcess(command, 0)

    monkeypatch.setattr(subprocess, "run", fake_run)

    setup_plain(layout, version="140")

    command, kwargs = calls[0]
    assert "https://get.pharo.org/64/140+vm" in command[-1]
    assert kwargs["cwd"] == layout.plain_dir
    assert kwargs["check"] is True
    assert layout.plain_dir.is_dir()


def test_setup_plain_downloads_only_the_image_when_an_external_vm_is_set(layout, monkeypatch):
    calls = []
    monkeypatch.setenv("PDS_PHARO_VM", "/opt/pharo/bin/pharo")
    monkeypatch.setattr(subprocess, "run", lambda command, **kw: calls.append(command))

    setup_plain(layout, version="140")

    assert "https://get.pharo.org/64/140" in calls[0][-1]
    assert "+vm" not in calls[0][-1]


def test_setup_plain_refuses_to_overwrite_existing_plain_dir(layout):
    layout.plain_dir.mkdir()

    with pytest.raises(FileExistsError):
        setup_plain(layout, version="140")


def test_setup_plain_replaces_existing_plain_dir_when_forced(layout, monkeypatch):
    layout.plain_dir.mkdir()
    (layout.plain_dir / "old.image").write_text("old")
    monkeypatch.setattr(subprocess, "run", lambda command, **kw: subprocess.CompletedProcess(command, 0))

    setup_plain(layout, version="140", force=True)

    assert not (layout.plain_dir / "old.image").exists()


@pytest.mark.parametrize("version", ["", "14.0", "140; rm -rf ~", "$(id)"])
def test_setup_plain_rejects_non_numeric_version_before_touching_plain_dir(layout, monkeypatch, version):
    layout.plain_dir.mkdir()
    monkeypatch.setattr(subprocess, "run", lambda command, **kw: pytest.fail("must not run the installer"))

    with pytest.raises(ValueError):
        setup_plain(layout, version=version, force=True)

    assert layout.plain_dir.is_dir()


def test_setup_plain_refuses_while_plain_pharo_is_referenced_even_when_forced(tmp_path, monkeypatch):
    shared_root = tmp_path / "global"
    shared_root.mkdir()
    write_locations(tmp_path, {"plainPharoPds": "global"})
    monkeypatch.setattr(subprocess, "run", lambda command, **kw: pytest.fail("must not run the installer"))

    with pytest.raises(ValueError, match="run `pds setup-plain` in that pds") as error:
        setup_plain(Layout(tmp_path), version="140", force=True)

    assert str(shared_root) in str(error.value)
    assert not (shared_root / "plain-pharo").exists()
