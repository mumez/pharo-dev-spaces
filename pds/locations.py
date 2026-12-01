"""Per-root `pds-locations.json`: use plain-pharo / dev-base built by other pds roots (see docs/configuration.md)."""

import json

from pds.config import reject_unknown_keys

LOCATIONS_FILE_NAME = "pds-locations.json"
PLAIN_PHARO_PDS_KEY = "plainPharoPds"
DEV_BASE_PDS_KEY = "devBasePds"
LOCATION_KEYS = {PLAIN_PHARO_PDS_KEY, DEV_BASE_PDS_KEY}


def load_locations(root):
    """{key: absolute root of the referenced pds} from root/pds-locations.json; {} without one.

    The referenced pds's own pds-locations.json is not followed."""
    locations_file = root / LOCATIONS_FILE_NAME
    if not locations_file.exists():
        return {}
    if not locations_file.is_file():
        raise ValueError(f"{locations_file}: exists but is not a file")
    try:
        locations = json.loads(locations_file.read_text())
    except json.JSONDecodeError as syntax_error:
        raise ValueError(f"{locations_file}: {syntax_error}") from syntax_error
    if not isinstance(locations, dict):
        raise ValueError(f"{locations_file}: must be a JSON object")  # noqa: TRY004 - bad config value
    reject_unknown_keys(locations_file, locations, LOCATION_KEYS)
    return {key: referenced_pds_root(locations_file, key, value) for key, value in locations.items()}


def referenced_pds_root(locations_file, key, value):
    if not isinstance(value, str):
        raise ValueError(f'{locations_file}: "{key}" must be a path string')  # noqa: TRY004 - bad config value
    pds_root = (locations_file.parent / value).resolve()
    if not pds_root.is_dir():
        raise ValueError(f'{locations_file}: "{key}" directory {pds_root} does not exist')
    return pds_root
