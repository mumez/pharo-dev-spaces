import shutil
import subprocess

from pds.locations import PLAIN_PHARO_PDS_KEY
from pds.pharo import external_pharo_vm


def setup_plain(layout, version, force=False):
    """Download a plain Pharo image + VM from get.pharo.org into plain-pharo/ (not one referenced elsewhere).

    With PDS_PHARO_VM set, only the image is downloaded."""
    layout.reject_building_referenced(PLAIN_PHARO_PDS_KEY, "setup-plain")
    if not version.isdecimal():
        raise ValueError(f"Pharo version must be digits like 140, got {version!r}")
    if layout.plain_dir.exists():
        if not force:
            raise FileExistsError(f"{layout.plain_dir} already exists (use --force to replace it)")
        shutil.rmtree(layout.plain_dir)
    layout.plain_dir.mkdir(parents=True)
    get_pharo_script = version if external_pharo_vm() else f"{version}+vm"
    subprocess.run(
        ["bash", "-c", f"curl -fsSL https://get.pharo.org/64/{get_pharo_script} | bash"],
        cwd=layout.plain_dir,
        check=True,
    )
