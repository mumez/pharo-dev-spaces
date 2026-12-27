import os
import socket
import subprocess
from dataclasses import dataclass

from pds.config import nearest_config
from pds.layout import Layout

# SIS starts in every image we launch; builds use their own port so they never clash with slots or 8086.
DEFAULT_STANDALONE_SIS_PORT = 8086  # reserved for a lone GUI/headless image (e.g. run-dev-base)
DEFAULT_BUILD_SIS_PORT = 8096  # past slot 5 (8091); 8092-8095 stay free for future slots
# Ripple (AgenticBrowser WebUI) also listens in every image; keep it next to the SIS port so images never share it.
RIPPLE_PORT_OFFSET_FROM_SIS = 1000


EXTERNAL_PHARO_VM_VARIABLE = "PDS_PHARO_VM"

HIGHEST_SIS_PORT = 65535 - RIPPLE_PORT_OFFSET_FROM_SIS  # Ripple (SIS + 1000) must stay a valid port


def configured_port(variable_name, config_key, default_port, highest_port=HIGHEST_SIS_PORT, config=None):
    """{"value", "source"} of a port (1-`highest_port`): env `variable_name` > pds.json ports.`config_key` > default.

    `config` is a preloaded `nearest_config()`; pds.json is read only when the environment does not decide."""
    environment_value = os.environ.get(variable_name)
    if environment_value:
        if not environment_value.isdigit() or not 1 <= int(environment_value) <= highest_port:
            raise ValueError(f"{variable_name} must be a port number (1-{highest_port}), got {environment_value!r}")
        return {"value": int(environment_value), "source": f"env:{variable_name}"}
    config = config or nearest_config()
    if config_key not in config["ports"]:
        return {"value": default_port, "source": "default"}
    config_value = config["ports"][config_key]
    if type(config_value) is not int or not 1 <= config_value <= highest_port:
        raise ValueError(
            f"{config['file']}: ports.{config_key} must be a port number (1-{highest_port}), got {config_value!r}"
        )
    return {"value": config_value, "source": "pds.json"}


def standalone_sis_port_setting(config=None):
    return configured_port("PDS_DEV_BASE_PORT", "devBasePort", DEFAULT_STANDALONE_SIS_PORT, config=config)


def standalone_sis_port():
    return standalone_sis_port_setting()["value"]


def build_sis_port_setting(config=None):
    return configured_port("PDS_BUILD_PORT", "buildPort", DEFAULT_BUILD_SIS_PORT, config=config)


def build_sis_port():
    return build_sis_port_setting()["value"]


class PharoRunError(RuntimeError):
    pass


class PortInUseError(RuntimeError):
    pass


@dataclass(frozen=True)
class PharoVmSetting:
    """The headless VM launcher in use and where that choice comes from (as printed by `pds config`)."""

    value: str
    source: str


def external_pharo_vm() -> str | None:
    """The Pharo VM executable named by PDS_PHARO_VM, or None to use the VM downloaded into plain-pharo/.

    For systems where the VM from get.pharo.org does not run (e.g. NixOS)."""
    return os.environ.get(EXTERNAL_PHARO_VM_VARIABLE) or None


def pharo_vm_setting(layout: Layout) -> PharoVmSetting:
    """The headless VM launcher: PDS_PHARO_VM > plain-pharo/pharo."""
    external_vm = external_pharo_vm()
    if external_vm:
        return PharoVmSetting(external_vm, f"env:{EXTERNAL_PHARO_VM_VARIABLE}")
    return PharoVmSetting(str(layout.plain_dir / "pharo"), "default")


def pharo_command(layout, image, *arguments):
    """Command line running `image` headless with the shared plain-pharo VM (or the external one)."""
    external_vm = external_pharo_vm()
    launcher = [external_vm, "--headless"] if external_vm else [str(layout.plain_dir / "pharo")]
    return [*launcher, str(image), *arguments]


def pharo_ui_command(layout, image, *arguments):
    """Command line running `image` with the GUI VM (plain-pharo/pharo-ui, or the external one)."""
    launcher = external_pharo_vm() or str(layout.plain_dir / "pharo-ui")
    return [launcher, str(image), *arguments]


def launch_pharo_ui(layout, image, port):
    """Replace this process with a GUI Pharo listening on `port`."""
    command = pharo_ui_command(layout, image)
    os.execvpe(command[0], command, pharo_environment(port))


def script_command(layout, image, script, save=False):
    """Build `pharo image st [...] script`.

    save=True  -> st --save --quit
    save=False -> st --quit
    save=None  -> st <script> only (script handles snapshot/quit, e.g. load_libs.st)
    """
    if save is None:
        return pharo_command(layout, image, "st", str(script))
    st_options = ["--save", "--quit"] if save else ["--quit"]
    return pharo_command(layout, image, "st", *st_options, str(script))


def keep_alive_command(layout, image):
    return pharo_command(layout, image, "eval", "--no-quit", "nil")


def default_ripple_port(sis_port):
    return sis_port + RIPPLE_PORT_OFFSET_FROM_SIS


def pharo_environment(port, ripple_port=None):
    """SIS listens on `port` and Ripple on `ripple_port` (default `port` + 1000), read at image startup."""
    return {
        **os.environ,
        "PHARO_SIS_PORT": str(port),
        "PHARO_RIPPLE_PORT": str(default_ripple_port(port) if ripple_port is None else ripple_port),
    }


def ensure_pharo_ports_available(environment):
    """Fail before launch: a busy port only shows up as a debugger inside the image (invisible when headless)."""
    for role, variable in (("SIS", "PHARO_SIS_PORT"), ("Ripple", "PHARO_RIPPLE_PORT")):
        role_port = int(environment[variable])
        if not is_port_available(role_port):
            raise PortInUseError(f"{role} port {role_port} is already in use by another process")


def is_port_available(port):
    """Bind like Pharo does (all interfaces); SO_REUSEADDR ignores sockets left in TIME_WAIT by a stopped image."""
    with socket.socket() as probe:
        probe.setsockopt(socket.SOL_SOCKET, socket.SO_REUSEADDR, 1)
        try:
            probe.bind(("0.0.0.0", port))
        except OSError:
            return False
    return True


def run_pharo(layout, image, script, port, timeout, save=False):
    """Run an .st script headless and wait for the image to quit."""
    command = script_command(layout, image, script, save=save)
    try:
        completed = subprocess.run(command, check=False, env=pharo_environment(port), timeout=timeout)
    except subprocess.TimeoutExpired as timeout_error:
        raise PharoRunError(f"{script} timed out after {timeout}s") from timeout_error
    if completed.returncode != 0:
        raise PharoRunError(f"{script} failed with exit code {completed.returncode}")
