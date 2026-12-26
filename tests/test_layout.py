from pds.layout import REPOSITORY_ROOT, Layout, resolved_root
from tests.test_locations import write_locations


def test_root_defaults_to_the_repository_pds_runs_from(tmp_path, monkeypatch):
    monkeypatch.chdir(tmp_path)

    assert resolved_root() == {"value": REPOSITORY_ROOT, "source": "default"}


def test_root_comes_from_pds_json(write_pds_json, tmp_path):
    config_file = write_pds_json()

    assert resolved_root() == {"value": tmp_path / "pds-root", "source": f"pds.json:{config_file}"}
    assert Layout.default().root == tmp_path / "pds-root"


def test_plain_and_dev_base_dirs_default_to_the_root(layout):
    assert layout.plain_dir == layout.root / "plain-pharo"
    assert layout.dev_base_dir == layout.root / "dev-base"
    assert layout.plain_dir_setting == {"value": layout.root / "plain-pharo", "source": "default"}


def test_plain_and_dev_base_dirs_come_from_pds_locations_json(tmp_path):
    plain_root = tmp_path / "plain-owner"
    dev_base_root = tmp_path / "dev-base-owner"
    plain_root.mkdir()
    dev_base_root.mkdir()
    project_root = tmp_path / "projA"
    project_root.mkdir()
    locations_file = write_locations(
        project_root, {"plainPharoPds": str(plain_root), "devBasePds": "../dev-base-owner"}
    )
    layout = Layout(project_root)

    assert layout.plain_dir == plain_root / "plain-pharo"
    assert layout.dev_base_dir == dev_base_root / "dev-base"
    assert layout.dev_base_dir_setting == {
        "value": dev_base_root / "dev-base",
        "source": f"pds-locations.json:{locations_file}",
    }
    assert layout.slots_dir == project_root / "slots"


def test_slot_template_dir_is_in_the_slots_dir_of_the_root(layout):
    assert layout.slot_template_dir == layout.root / "slots" / "template"
