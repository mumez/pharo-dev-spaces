from dataclasses import dataclass
from functools import cached_property
from pathlib import Path

from pds.config import nearest_config
from pds.locations import DEV_BASE_PDS_KEY, LOCATIONS_FILE_NAME, PLAIN_PHARO_PDS_KEY, load_locations

# pds-locations.json key -> the directory it takes from the referenced pds.
LOCATED_DIR_NAMES = {PLAIN_PHARO_PDS_KEY: "plain-pharo", DEV_BASE_PDS_KEY: "dev-base"}

REPOSITORY_ROOT = Path(__file__).resolve().parents[1]


@dataclass(frozen=True)
class Layout:
    """Directory layout of a pharo-dev-spaces root (see README.md)."""

    root: Path

    @classmethod
    def default(cls):
        return cls(resolved_root()["value"])

    @cached_property
    def locations(self):
        """Roots of other pds whose plain-pharo / dev-base this root uses (pds-locations.json)."""
        return load_locations(self.root)

    @property
    def locations_file(self):
        return self.root / LOCATIONS_FILE_NAME

    @property
    def plain_dir_setting(self):
        return self.location_setting(PLAIN_PHARO_PDS_KEY)

    @property
    def dev_base_dir_setting(self):
        return self.location_setting(DEV_BASE_PDS_KEY)

    @property
    def plain_dir(self):
        return self.plain_dir_setting["value"]

    @property
    def dev_base_dir(self):
        return self.dev_base_dir_setting["value"]

    def location_setting(self, location_key):
        """{"value", "source"} of the directory for `location_key`: in the pds it references, or in this root."""
        dir_name = LOCATED_DIR_NAMES[location_key]
        referenced_root = self.locations.get(location_key)
        if referenced_root is None:
            return {"value": self.root / dir_name, "source": "default"}
        return {"value": referenced_root / dir_name, "source": f"{LOCATIONS_FILE_NAME}:{self.locations_file}"}

    def build_instruction(self, location_key, command):
        """How to build the directory for `location_key`: `command` here, or in the pds it references."""
        referenced_root = self.locations.get(location_key)
        if referenced_root is None:
            return f"run `pds {command}` first"
        return (
            f"{LOCATED_DIR_NAMES[location_key]} is used from {referenced_root} ({location_key} in "
            f"{self.locations_file}); run `pds {command}` in that pds instead"
        )

    def reject_building_referenced(self, location_key, command):
        """Refuse to build the directory for `location_key` while pds-locations.json points it at another pds."""
        if location_key in self.locations:
            raise ValueError(self.build_instruction(location_key, command))

    @property
    def slots_dir(self):
        return self.root / "slots"

    @property
    def slot_template_dir(self):
        """User files that every `slot N reset` copies into the slot."""
        return self.slots_dir / "template"

    @property
    def snapshots_dir(self):
        return self.root / "snapshots"

    @property
    def current_snapshot_dir(self):
        return self.snapshots_dir / "current"

    @property
    def archives_dir(self):
        return self.root / "archives"

    @property
    def projects_file(self):
        return self.root / "st-projects.json"


def resolved_root(config=None):
    """{"value", "source"} of the pds root: the nearest pds.json's directory > REPOSITORY_ROOT.

    `config` is a preloaded `nearest_config()`."""
    config = config or nearest_config()
    if config["file"]:
        return {"value": config["directory"], "source": f"pds.json:{config['file']}"}
    return {"value": REPOSITORY_ROOT, "source": "default"}
