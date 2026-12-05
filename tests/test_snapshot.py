import json
import tarfile
from datetime import datetime
from pathlib import Path

import pytest

from pds import snapshot
from pds.image_dir import image_path
from pds.snapshot import SnapshotBuildError, SnapshotTestFailure, build_snapshot
from pds.sources import FetchedSource
from pds.st_script import FORGET_ICEBERG_CACHE_REPOSITORIES_SCRIPT
from tests.test_image_dir import make_image_dir

BUILT_AT = datetime(2026, 10, 13, 9, 30, 15)
PROJECT = {
    "repository": "/repos/Historia",
    "baseline": "Historia",
    "srcDir": "src",
    "groups": ["default"],
}


def fake_fetch_project_sources(projects, extract_root):
    src_path = Path(extract_root) / "Historia" / "src"
    for package in ("BaselineOfHistoria", "Historia-Core", "Historia-Tests"):
        (src_path / package).mkdir(parents=True)
    (src_path / ".properties").write_text("{}")
    return [FetchedSource(projects[0], "abc123", src_path)]


@pytest.fixture
def build_layout(layout, monkeypatch):
    make_image_dir(layout.plain_dir)
    make_image_dir(layout.dev_base_dir)
    layout.projects_file.write_text(json.dumps([PROJECT]))
    monkeypatch.setattr(snapshot, "fetch_project_sources", fake_fetch_project_sources)
    return layout


def fake_pharo_run(test_results, runs=None):
    def run(layout, image, script, port, timeout, save=False):
        if runs is not None:
            runs.append({"image": image.read_text(), "script": script.read_text()})
        (image.parent / "pharo-local" / "iceberg").mkdir(parents=True, exist_ok=True)
        (image.parent / snapshot.TEST_RESULTS_FILE_NAME).write_text(json.dumps(test_results))

    return run


PASSED = {"run": 2, "passed": 2, "failures": [], "errors": []}


def test_full_build_loads_baselines_with_metacello_onto_dev_base(build_layout, monkeypatch):
    (build_layout.dev_base_dir / "Pharo.image").write_text("dev-base")
    runs = []
    monkeypatch.setattr(snapshot, "run_pharo", fake_pharo_run(PASSED, runs))

    build_snapshot(build_layout, full=True, built_at=BUILT_AT)

    assert runs[0]["image"] == "dev-base"
    assert "baseline: (each at: 1)" in runs[0]["script"]
    assert "#( #( 'Historia' 'tonel://" in runs[0]["script"]
    assert "#( 'default' ) ) )." in runs[0]["script"]
    assert "onConflict: preferLoadedLocalDependency" in runs[0]["script"]


def test_build_tests_package_directories_of_src_dir_except_baseline(build_layout, monkeypatch):
    runs = []
    monkeypatch.setattr(snapshot, "run_pharo", fake_pharo_run(PASSED, runs))

    build_snapshot(build_layout, full=True, built_at=BUILT_AT)

    assert "#( 'Historia-Core' 'Historia-Tests' ) do: [ :packageName |" in runs[0]["script"]


def test_successful_build_replaces_current_snapshot(build_layout, monkeypatch):
    monkeypatch.setattr(snapshot, "run_pharo", fake_pharo_run(PASSED))

    build_snapshot(build_layout, full=True, built_at=BUILT_AT)

    current_dir = build_layout.current_snapshot_dir
    assert image_path(current_dir).exists()
    assert not (current_dir / "pharo-local" / "iceberg").exists()
    assert not (current_dir / snapshot.TEST_RESULTS_FILE_NAME).exists()
    assert not list(current_dir.glob("*.st"))


def test_successful_build_writes_manifest(build_layout, monkeypatch):
    monkeypatch.setattr(snapshot, "run_pharo", fake_pharo_run(PASSED))

    build_snapshot(build_layout, full=True, built_at=BUILT_AT)

    manifest = json.loads((build_layout.snapshots_dir / "2026-10-13.json").read_text())
    assert manifest == {
        "date": "2026-10-13",
        "builtAt": "2026-10-13T09:30:15",
        "mode": "full",
        "base": "dev-base",
        "repositories": [
            {"repository": "/repos/Historia", "baseline": "Historia", "sha": "abc123", "branch": "develop"}
        ],
        "tests": PASSED,
    }


def test_successful_build_returns_written_manifest(build_layout, monkeypatch):
    monkeypatch.setattr(snapshot, "run_pharo", fake_pharo_run(PASSED))

    manifest = build_snapshot(build_layout, full=True, built_at=BUILT_AT)

    assert manifest == json.loads((build_layout.snapshots_dir / "2026-10-13.json").read_text())


def test_manifest_records_configured_branch(build_layout, monkeypatch):
    build_layout.projects_file.write_text(json.dumps([{**PROJECT, "branch": "main"}]))
    monkeypatch.setattr(snapshot, "run_pharo", fake_pharo_run(PASSED))

    build_snapshot(build_layout, full=True, built_at=BUILT_AT)

    manifest = json.loads((build_layout.snapshots_dir / "2026-10-13.json").read_text())
    assert manifest["repositories"][0]["branch"] == "main"


def test_successful_build_archives_snapshot_image(build_layout, monkeypatch):
    monkeypatch.setattr(snapshot, "run_pharo", fake_pharo_run(PASSED))

    build_snapshot(build_layout, full=True, built_at=BUILT_AT)

    with tarfile.open(build_layout.archives_dir / "2026-10-13.tar.gz") as archive:
        assert "Pharo.image" in archive.getnames()


def test_failing_tests_keep_previous_snapshot(build_layout, monkeypatch):
    make_image_dir(build_layout.current_snapshot_dir)
    (build_layout.current_snapshot_dir / "Pharo.image").write_text("previous")
    failed = {"run": 2, "passed": 1, "failures": ["HistoriaTest>>#testA"], "errors": []}
    monkeypatch.setattr(snapshot, "run_pharo", fake_pharo_run(failed))

    with pytest.raises(SnapshotBuildError, match="HistoriaTest>>#testA"):
        build_snapshot(build_layout, full=True, built_at=BUILT_AT)

    assert (build_layout.current_snapshot_dir / "Pharo.image").read_text() == "previous"
    assert not (build_layout.snapshots_dir / "2026-10-13.json").exists()


def test_failing_tests_raise_failure_with_unsaved_manifest(build_layout, monkeypatch):
    failed = {"run": 3, "passed": 1, "failures": ["HistoriaTest>>#testA"], "errors": ["HistoriaTest>>#testB"]}
    monkeypatch.setattr(snapshot, "run_pharo", fake_pharo_run(failed))

    with pytest.raises(SnapshotTestFailure, match="2 of 3 tests failed") as failure:
        build_snapshot(build_layout, full=True, built_at=BUILT_AT)

    assert failure.value.result == {
        "date": "2026-10-13",
        "builtAt": "2026-10-13T09:30:15",
        "mode": "full",
        "base": "dev-base",
        "repositories": [
            {"repository": "/repos/Historia", "baseline": "Historia", "sha": "abc123", "branch": "develop"}
        ],
        "tests": failed,
    }
    assert isinstance(failure.value, SnapshotBuildError)
    assert not list(build_layout.snapshots_dir.glob("*.json"))
    assert not build_layout.archives_dir.exists() or not list(build_layout.archives_dir.iterdir())


def make_current_snapshot(layout, manifest_date="2026-10-12"):
    make_image_dir(layout.current_snapshot_dir)
    (layout.current_snapshot_dir / "Pharo.image").write_text("current")
    repositories = [{"repository": PROJECT["repository"], "sha": "abc123"}]
    layout.snapshots_dir.joinpath(f"{manifest_date}.json").write_text(json.dumps({"repositories": repositories}))


def test_incremental_build_loads_baselines_with_metacello_onto_current_snapshot(build_layout, monkeypatch):
    make_current_snapshot(build_layout)
    runs = []
    monkeypatch.setattr(snapshot, "run_pharo", fake_pharo_run(PASSED, runs))

    build_snapshot(build_layout, built_at=BUILT_AT)

    assert runs[0]["image"] == "current"
    assert "#( #( 'Historia' 'tonel://" in runs[0]["script"]


def test_incremental_manifest_records_previous_snapshot_as_base(build_layout, monkeypatch):
    make_current_snapshot(build_layout, "2026-10-12")
    monkeypatch.setattr(snapshot, "run_pharo", fake_pharo_run(PASSED))

    build_snapshot(build_layout, built_at=BUILT_AT)

    manifest = json.loads((build_layout.snapshots_dir / "2026-10-13.json").read_text())
    assert manifest["mode"] == "incremental"
    assert manifest["base"] == "2026-10-12"


def test_incremental_build_requires_current_snapshot(build_layout):
    with pytest.raises(SnapshotBuildError, match="--full"):
        build_snapshot(build_layout, built_at=BUILT_AT)


def test_load_script_forgets_iceberg_cache_repositories_before_and_after_loading(tmp_path):
    """remove_iceberg_cache deletes their clones: stale registrations break loading the same packages again."""
    script = snapshot.load_script([FetchedSource(PROJECT, "abc123", tmp_path)], [PROJECT])

    forget = f"'{FORGET_ICEBERG_CACHE_REPOSITORIES_SCRIPT}' asFileReference fileIn."
    load = script.index("Metacello new\n")
    assert script.index(forget) < load < script.rindex(forget)


def test_load_script_keeps_every_local_project_registered_at_its_working_tree_around_the_load(tmp_path):
    """The fetched sources are deleted after the build: a registration keeping them breaks the next load."""
    other_project = {"repository": "/repos/Stick", "baseline": "Stick", "srcDir": "repository", "groups": ["default"]}
    script = snapshot.load_script([FetchedSource(PROJECT, "abc123", tmp_path)], [PROJECT, other_project])

    assert (
        "localProjects := #( #( 'Historia' 'tonel:///repos/Historia/src' ) #( 'Stick' 'tonel:///repos/Stick/repository' ) )."
        in script
    )
    assert f"projects := #( #( 'Historia' 'tonel://{tmp_path}' #( 'default' ) ) )." in script
    register = "registerLocalProjectsAtWorkingTrees value."
    lock = "projects do: [ :each | Metacello new baseline: (each at: 1); repository: (each at: 2); lock ]."
    load = script.index("Metacello new\n")
    assert script.index(register) < script.index(lock) < load < script.rindex(register)


def test_load_script_loads_over_packages_modified_in_the_image(tmp_path):
    """A headless image would block forever on the MCMergeOrLoadWarning dialog."""
    script = snapshot.load_script([FetchedSource(PROJECT, "abc123", tmp_path)], [PROJECT])

    assert "on: MCMergeOrLoadWarning do: [ :warning | warning load ]" in script


def test_forget_iceberg_cache_repositories_script_selects_repositories_inside_pharo_local_iceberg():
    script = FORGET_ICEBERG_CACHE_REPOSITORIES_SCRIPT.read_text()

    assert "FileLocator localDirectory / 'iceberg'" in script
    assert "forget" in script


TONEL_BASELINE = """Class {{
	#name : 'BaselineOfPdsProbe',
	#superclass : 'BaselineOf',
	#category : 'BaselineOfPdsProbe',
	#package : 'BaselineOfPdsProbe'
}}

{{ #category : 'baselines' }}
BaselineOfPdsProbe >> baseline: spec [
	<baseline>
	spec for: #common do: [ {packages} ]
]
"""
TONEL_CLASS = """Class {{
	#name : 'PdsProbe',
	#superclass : 'Object',
	#category : 'PdsProbe',
	#package : 'PdsProbe'
}}
{methods}"""
TONEL_METHOD = """
{{ #category : 'probe' }}
PdsProbe >> {selector} [
	^ 1
]
"""


def write_probe_repository(src_dir, selectors, extra_packages=()):
    """PdsProbe holds `selectors`; each extra package is an empty package declared in the baseline."""
    packages = ("PdsProbe", *extra_packages)
    for package in ("BaselineOfPdsProbe", *packages):
        (src_dir / package).mkdir(parents=True, exist_ok=True)
        (src_dir / package / "package.st").write_text(f"Package {{ #name : '{package}' }}\n")
    declarations = " ".join(f"spec package: '{package}'." for package in packages)
    (src_dir / "BaselineOfPdsProbe" / "BaselineOfPdsProbe.class.st").write_text(
        TONEL_BASELINE.format(packages=declarations)
    )
    methods = "".join(TONEL_METHOD.format(selector=selector) for selector in selectors)
    (src_dir / "PdsProbe" / "PdsProbe.class.st").write_text(TONEL_CLASS.format(methods=methods))


def probe_project(src_dir):
    return {"repository": str(src_dir.parent), "baseline": "PdsProbe", "srcDir": src_dir.name, "groups": ["default"]}


@pytest.mark.pharo
def test_reloading_a_baseline_applies_changed_methods_and_baseline(pharo_layout, tmp_path):
    from pds.image_dir import copy_image
    from pds.pharo import run_pharo

    image_dir = tmp_path / "image"
    copy_image(pharo_layout, pharo_layout.plain_dir, image_dir)
    src_dir = tmp_path / "src"
    result_file = tmp_path / "result.txt"
    script = tmp_path / "load.st"
    probe_source = FetchedSource(probe_project(src_dir), "sha", src_dir)

    def load_and_describe_image():
        script.write_text(
            snapshot.load_script([probe_source], [probe_source.project])
            + f"\n'{result_file}' asFileReference ensureDelete; writeStreamDo: [ :s | "
            "s nextPutAll: ((Smalltalk at: #PdsProbe) selectors sorted joinUsing: ' '); cr; "
            "print: (PackageOrganizer default hasPackage: 'PdsProbe-Added') ]."
        )
        run_pharo(pharo_layout, image_dir / "Pharo.image", script, port=8097, timeout=120, save=True)
        selectors, has_added_package = result_file.read_text().splitlines()
        return selectors.split(), has_added_package == "true"

    write_probe_repository(src_dir, ["kept", "removed"])
    assert load_and_describe_image() == (["kept", "removed"], False)

    write_probe_repository(src_dir, ["kept", "added"], extra_packages=["PdsProbe-Added"])
    assert load_and_describe_image() == (["added", "kept"], True)


@pytest.mark.pharo
def test_load_script_forgets_only_repositories_registered_inside_the_iceberg_cache(pharo_layout, tmp_path):
    from pds.image_dir import copy_image
    from pds.pharo import run_pharo

    image_dir = tmp_path / "image"
    copy_image(pharo_layout, pharo_layout.plain_dir, image_dir)
    src_dir = tmp_path / "src"
    write_probe_repository(src_dir, ["kept"])
    kept_location = tmp_path / "elsewhere" / "PdsKeptRepository"
    kept_location.mkdir(parents=True)
    result_file = tmp_path / "result.txt"
    script = tmp_path / "load.st"
    register = (
        "IceRepository registerRepository: (IceLibgitRepository new name: 'PdsCachedRepository'; "
        "location: FileLocator localDirectory / 'iceberg' / 'pds' / 'PdsCachedRepository'; yourself).\n"
        "IceRepository registerRepository: (IceLibgitRepository new name: 'PdsKeptRepository'; "
        f"location: '{kept_location}' asFileReference; yourself).\n"
    )
    script.write_text(register)
    run_pharo(pharo_layout, image_dir / "Pharo.image", script, port=8097, timeout=120, save=True)
    script.write_text(
        snapshot.load_script([FetchedSource(probe_project(src_dir), "sha", src_dir)], [probe_project(src_dir)])
        + f"\n'{result_file}' asFileReference ensureDelete; writeStreamDo: [ :s | "
        "s nextPutAll: ((IceRepository registry collect: [ :each | each name ]) asArray "
        "select: [ :each | each beginsWith: 'Pds' ]) sorted asArray printString ]."
    )

    run_pharo(pharo_layout, image_dir / "Pharo.image", script, port=8097, timeout=120, save=True)

    assert result_file.read_text() == "#('PdsKeptRepository')"


@pytest.mark.pharo
def test_reloading_a_baseline_replaces_a_package_modified_in_the_image(pharo_layout, tmp_path):
    from pds.image_dir import copy_image
    from pds.pharo import run_pharo

    image_dir = tmp_path / "image"
    copy_image(pharo_layout, pharo_layout.plain_dir, image_dir)
    src_dir = tmp_path / "src"
    result_file = tmp_path / "result.txt"
    script = tmp_path / "load.st"
    probe_source = FetchedSource(probe_project(src_dir), "sha", src_dir)
    write_probe_repository(src_dir, ["kept"])
    script.write_text(
        snapshot.load_script([probe_source], [probe_source.project])
        + "\n(Smalltalk at: #PdsProbe) compile: 'changedInImage ^ 2' classified: 'probe'."
    )
    run_pharo(pharo_layout, image_dir / "Pharo.image", script, port=8097, timeout=120, save=True)

    write_probe_repository(src_dir, ["kept", "added"])
    script.write_text(
        snapshot.load_script([probe_source], [probe_source.project])
        + f"\n'{result_file}' asFileReference ensureDelete; writeStreamDo: [ :s | "
        "s nextPutAll: ((Smalltalk at: #PdsProbe) selectors sorted joinUsing: ' ') ]."
    )
    run_pharo(pharo_layout, image_dir / "Pharo.image", script, port=8097, timeout=60, save=True)

    assert result_file.read_text() == "added kept"


DEPENDENT_TONEL_BASELINE = """Class {{
	#name : 'BaselineOf{name}',
	#superclass : 'BaselineOf',
	#category : 'BaselineOf{name}',
	#package : 'BaselineOf{name}'
}}

{{ #category : 'baselines' }}
BaselineOf{name} >> baseline: spec [
	<baseline>
	spec for: #common do: [ {dependencies}spec package: '{name}' ]
]
"""


DEPENDENT_TONEL_CLASS = """Class {{
	#name : '{name}',
	#superclass : 'Object',
	#category : '{name}',
	#package : '{name}'
}}

{{ #category : 'probe' }}
{name} >> {selector} [
	^ 1
]
"""


def write_dependent_probe_repository(src_dir, name, depends_on=None, selector=None):
    """Package `name`, holding class `name` with `selector` if given (else empty);
    with `depends_on` (baseline name, repository URL), its baseline references it."""
    for package in (f"BaselineOf{name}", name):
        (src_dir / package).mkdir(parents=True, exist_ok=True)
        (src_dir / package / "package.st").write_text(f"Package {{ #name : '{package}' }}\n")
    dependencies = (
        f"spec baseline: '{depends_on[0]}' with: [ spec repository: '{depends_on[1]}' ]. " if depends_on else ""
    )
    (src_dir / f"BaselineOf{name}" / f"BaselineOf{name}.class.st").write_text(
        DEPENDENT_TONEL_BASELINE.format(name=name, dependencies=dependencies)
    )
    if selector:
        (src_dir / name / f"{name}.class.st").write_text(DEPENDENT_TONEL_CLASS.format(name=name, selector=selector))


def extract_probe_sources(extract_root, loaded_projects):
    """Copy each project's working-tree srcDir under `extract_root`, as fetch_project_sources does."""
    import shutil

    sources = []
    for project in loaded_projects:
        src_path = extract_root / project["baseline"] / "src"
        shutil.copytree(Path(project["repository"]) / "src", src_path)
        sources.append(FetchedSource(project, "sha", src_path))
    return sources


def build_probe_snapshot_with_deleted_sources(pharo_layout, tmp_path):
    """An image with PdsProbeA and PdsProbeB loaded from a since-deleted temp dir, like snapshots/current.

    B references A by another URL (standing in for github://...) holding a different A (`remote`
    instead of the working tree's `local`), so resolving A to that URL is visible in the image."""
    import shutil

    from pds.image_dir import copy_image
    from pds.pharo import run_pharo

    image_dir = tmp_path / "image"
    copy_image(pharo_layout, pharo_layout.plain_dir, image_dir)
    remote_a_src = tmp_path / "remote" / "PdsProbeA" / "src"
    write_dependent_probe_repository(remote_a_src, "PdsProbeA", selector="remote")
    projects = []
    for name, depends_on, selector in (
        ("PdsProbeA", None, "local"),
        ("PdsProbeB", ("PdsProbeA", f"tonel://{remote_a_src}"), None),
    ):
        working_tree = tmp_path / "repos" / name
        write_dependent_probe_repository(working_tree / "src", name, depends_on, selector)
        projects.append({"repository": str(working_tree), "baseline": name, "srcDir": "src", "groups": ["default"]})
    first_extract_root = tmp_path / "pds-sources-first"
    script = tmp_path / "load.st"
    script.write_text(snapshot.load_script(extract_probe_sources(first_extract_root, projects), projects))
    run_pharo(pharo_layout, image_dir / "Pharo.image", script, port=8097, timeout=120, save=True)
    shutil.rmtree(first_extract_root)
    return image_dir, projects


def describe_probe_image_script(result_file):
    """Writes A's selectors, then the registered repository of each PdsProbe project, one per line."""
    return (
        f"\n'{result_file}' asFileReference ensureDelete; writeStreamDo: [ :s | "
        "s nextPutAll: ((Smalltalk at: #PdsProbeA) selectors sorted joinUsing: ' '). "
        "(MetacelloProjectRegistration registry projects select: [ :each | "
        "each name beginsWith: 'PdsProbe' ]) do: [ :each | "
        "s cr; nextPutAll: each repositoryDescriptions first ] ]."
    )


@pytest.mark.pharo
def test_loading_a_project_again_after_its_previous_sources_were_deleted(pharo_layout, tmp_path):
    """A dependency loaded from a deleted temp dir is resolved through its working tree, not the stale path."""
    from pds.pharo import run_pharo

    image_dir, projects = build_probe_snapshot_with_deleted_sources(pharo_layout, tmp_path)
    result_file = tmp_path / "result.txt"
    script = tmp_path / "load.st"
    script.write_text(
        snapshot.load_script(extract_probe_sources(tmp_path / "pds-sources-second", projects[1:]), projects)
        + describe_probe_image_script(result_file)
    )
    run_pharo(pharo_layout, image_dir / "Pharo.image", script, port=8097, timeout=120, save=True)

    a_selectors, *registered_repositories = result_file.read_text().splitlines()
    assert a_selectors == "local"
    assert sorted(registered_repositories) == [
        f"tonel://{tmp_path}/repos/PdsProbeA/src",
        f"tonel://{tmp_path}/repos/PdsProbeB/src",
    ]
