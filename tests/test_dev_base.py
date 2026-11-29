import pytest

from pds import dev_base
from pds.dev_base import DEV_BASE_LIBS_DIR, load_libs_script, prepare_dev_base, run_dev_base
from pds.layout import Layout
from pds.pharo import PharoRunError
from pds.st_script import FORGET_ICEBERG_CACHE_REPOSITORIES_SCRIPT
from tests.test_image_dir import make_image_dir
from tests.test_locations import write_locations


@pytest.fixture
def plain_layout(layout):
    make_image_dir(layout.plain_dir)
    (layout.plain_dir / "Pharo14.0-64bit-abc.sources").write_text("sources")
    return layout


def fake_successful_run(layout, image, script, port, timeout, save=False):
    assert save is None
    assert script.name == "load_libs.st"
    assert f"'{DEV_BASE_LIBS_DIR}' asFileReference" in script.read_text()
    (image.parent / "pharo-local" / "iceberg" / "Sis").mkdir(parents=True)


def test_prepare_dev_base_creates_image_without_iceberg_cache(plain_layout, monkeypatch):
    monkeypatch.setattr(dev_base, "run_pharo", fake_successful_run)

    prepare_dev_base(plain_layout)

    assert (plain_layout.dev_base_dir / "Pharo.image").exists()
    assert not (plain_layout.dev_base_dir / "pharo-local" / "iceberg").exists()


def test_default_libs_are_only_agentic_browser():
    assert {path.name for path in DEV_BASE_LIBS_DIR.glob("*.st")} == {"001_agentic_browser.st"}


def test_load_libs_script_files_in_libs_in_name_order_naming_failures_then_saves(tmp_path):
    script = load_libs_script(tmp_path / "it's libs")

    assert "'" + str(tmp_path / "it''s libs") + "' asFileReference filesMatching: '*.st'" in script
    assert "sorted: [ :a :b | a basename < b basename ]" in script
    assert "[ each fileIn ] on: Error do:" in script
    assert "each basename , ' failed: '" in script
    assert script.rstrip().endswith("Smalltalk snapshot: true andQuit: true.")


def test_prepare_dev_base_leaves_nothing_behind_on_failure(plain_layout, monkeypatch):
    def failing_run(*args, **kwargs):
        raise PharoRunError("load failed")

    monkeypatch.setattr(dev_base, "run_pharo", failing_run)

    with pytest.raises(PharoRunError):
        prepare_dev_base(plain_layout)

    assert list(plain_layout.root.glob("dev-base*")) == []


def test_prepare_dev_base_refuses_to_overwrite_without_force(plain_layout):
    plain_layout.dev_base_dir.mkdir()

    with pytest.raises(FileExistsError):
        prepare_dev_base(plain_layout)


def test_prepare_dev_base_replaces_existing_when_forced(plain_layout, monkeypatch):
    plain_layout.dev_base_dir.mkdir()
    (plain_layout.dev_base_dir / "stale").write_text("stale")
    monkeypatch.setattr(dev_base, "run_pharo", fake_successful_run)

    prepare_dev_base(plain_layout, force=True)

    assert not (plain_layout.dev_base_dir / "stale").exists()
    assert (plain_layout.dev_base_dir / "Pharo.image").exists()


def test_run_dev_base_requires_prepared_image(layout):
    with pytest.raises(FileNotFoundError, match="prepare-dev-base"):
        run_dev_base(layout)


def test_run_dev_base_launches_gui_on_standalone_port(plain_layout, monkeypatch):
    make_image_dir(plain_layout.dev_base_dir)
    calls = []
    monkeypatch.setattr(dev_base, "launch_pharo_ui", lambda layout, image, port: calls.append((image, port)))

    run_dev_base(plain_layout)

    assert calls == [(plain_layout.dev_base_dir / "Pharo.image", 8086)]


def test_run_dev_base_uses_pds_dev_base_port(plain_layout, monkeypatch):
    make_image_dir(plain_layout.dev_base_dir)
    monkeypatch.setenv("PDS_DEV_BASE_PORT", "18086")
    calls = []
    monkeypatch.setattr(dev_base, "launch_pharo_ui", lambda layout, image, port: calls.append(port))

    run_dev_base(plain_layout)

    assert calls == [18086]


def test_load_libs_script_forgets_iceberg_cache_repositories_before_saving(tmp_path):
    script = load_libs_script(tmp_path)

    forget = f"'{FORGET_ICEBERG_CACHE_REPOSITORIES_SCRIPT}' asFileReference fileIn."
    assert forget in script
    assert script.index(forget) < script.index("Smalltalk snapshot: true andQuit: true.")


def test_prepare_dev_base_refuses_while_dev_base_is_referenced_even_when_forced(tmp_path, monkeypatch):
    shared_root = tmp_path / "global"
    project_root = tmp_path / "projA"
    shared_root.mkdir()
    project_root.mkdir()
    write_locations(project_root, {"devBasePds": "../global"})
    monkeypatch.setattr(dev_base, "run_pharo", lambda *args, **kwargs: pytest.fail("must not build"))

    with pytest.raises(ValueError, match="run `pds prepare-dev-base` in that pds") as error:
        prepare_dev_base(Layout(project_root), force=True)

    assert str(shared_root) in str(error.value)
    assert not (shared_root / "dev-base").exists()


def test_prepare_dev_base_builds_local_dev_base_from_referenced_plain_pharo(tmp_path, monkeypatch):
    shared_root = tmp_path / "global"
    project_root = tmp_path / "projA"
    make_image_dir(shared_root / "plain-pharo")
    (shared_root / "plain-pharo" / "Pharo14.0-64bit-abc.sources").write_text("sources")
    project_root.mkdir()
    write_locations(project_root, {"plainPharoPds": "../global"})
    monkeypatch.setattr(dev_base, "run_pharo", fake_successful_run)

    prepare_dev_base(Layout(project_root))

    local_dev_base_dir = project_root / "dev-base"
    assert (local_dev_base_dir / "Pharo.image").exists()
    sources_link = local_dev_base_dir / "Pharo14.0-64bit-abc.sources"
    assert sources_link.resolve() == shared_root / "plain-pharo" / "Pharo14.0-64bit-abc.sources"


def test_run_dev_base_launches_referenced_dev_base(tmp_path, monkeypatch):
    shared_root = tmp_path / "global"
    project_root = tmp_path / "projA"
    make_image_dir(shared_root / "dev-base")
    project_root.mkdir()
    write_locations(project_root, {"devBasePds": str(shared_root)})
    calls = []
    monkeypatch.setattr(dev_base, "launch_pharo_ui", lambda layout, image, port: calls.append(image))

    run_dev_base(Layout(project_root))

    assert calls == [shared_root / "dev-base" / "Pharo.image"]


def test_run_dev_base_points_at_the_referenced_pds_when_its_dev_base_is_missing(tmp_path):
    shared_root = tmp_path / "global"
    project_root = tmp_path / "projA"
    shared_root.mkdir()
    project_root.mkdir()
    write_locations(project_root, {"devBasePds": "../global"})

    with pytest.raises(FileNotFoundError, match="run `pds prepare-dev-base` in that pds") as error:
        run_dev_base(Layout(project_root))

    assert str(shared_root / "dev-base" / "Pharo.image") in str(error.value)
