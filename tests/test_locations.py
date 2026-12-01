import json

import pytest

from pds.locations import LOCATIONS_FILE_NAME, load_locations


def write_locations(root, locations):
    locations_file = root / LOCATIONS_FILE_NAME
    locations_file.write_text(json.dumps(locations))
    return locations_file


def test_no_locations_file_gives_no_locations(tmp_path):
    assert load_locations(tmp_path) == {}


def test_absolute_and_relative_pds_roots_are_resolved_from_the_locations_file(tmp_path):
    shared_root = tmp_path / "global"
    shared_root.mkdir()
    project_root = tmp_path / "projA"
    project_root.mkdir()
    write_locations(project_root, {"plainPharoPds": str(shared_root), "devBasePds": "../global"})

    assert load_locations(project_root) == {"plainPharoPds": shared_root, "devBasePds": shared_root}


def test_each_key_is_optional(tmp_path):
    write_locations(tmp_path, {"devBasePds": "."})

    assert load_locations(tmp_path) == {"devBasePds": tmp_path}


@pytest.mark.parametrize(
    ("locations", "message"),
    [
        ([], "object"),
        ({"plainPharoPds": 1}, "plainPharoPds"),
        ({"devBasePds": "missing"}, "does not exist"),
        ({"plainPharo": "."}, "unknown keys"),
    ],
)
def test_invalid_locations_are_rejected_with_the_file_name(tmp_path, locations, message):
    write_locations(tmp_path, locations)

    with pytest.raises(ValueError, match=message) as error:
        load_locations(tmp_path)

    assert LOCATIONS_FILE_NAME in str(error.value)


def test_malformed_json_is_rejected_with_the_file_name(tmp_path):
    (tmp_path / LOCATIONS_FILE_NAME).write_text("{")

    with pytest.raises(ValueError, match=LOCATIONS_FILE_NAME):
        load_locations(tmp_path)


def test_locations_of_the_referenced_pds_are_not_followed(tmp_path):
    shared_root = tmp_path / "global"
    other_root = tmp_path / "other"
    shared_root.mkdir()
    other_root.mkdir()
    write_locations(shared_root, {"plainPharoPds": str(other_root)})
    project_root = tmp_path / "projA"
    project_root.mkdir()
    write_locations(project_root, {"plainPharoPds": "../global"})

    assert load_locations(project_root) == {"plainPharoPds": shared_root}


def test_locations_path_that_is_not_a_file_is_rejected(tmp_path):
    (tmp_path / LOCATIONS_FILE_NAME).mkdir()

    with pytest.raises(ValueError, match="not a file"):
        load_locations(tmp_path)
