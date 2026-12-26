"""Operations on directories holding a Pharo.image / Pharo.changes pair."""

import shutil
from contextlib import contextmanager
from pathlib import Path

IMAGE_FILE_NAMES = ("Pharo.image", "Pharo.changes")


def image_path(image_dir):
    return Path(image_dir) / "Pharo.image"


def copy_image(layout, source_dir, target_dir):
    """Copy image + changes into target_dir and link the plain-pharo sources (shared, read-only)."""
    target_dir.mkdir(parents=True)
    for name in IMAGE_FILE_NAMES:
        shutil.copy2(source_dir / name, target_dir / name)
    for plain_sources in layout.plain_dir.glob("*.sources"):
        (target_dir / plain_sources.name).symlink_to(plain_sources.resolve())


def remove_iceberg_cache(image_dir):
    """Iceberg clones of Metacello dependencies are not needed after loading.

    st/forget_iceberg_cache_repositories.st forgets the image's registrations of these clones; keep both in sync.
    A pharo-local linked from slots/template belongs to the user and is left alone."""
    local_dir = Path(image_dir) / "pharo-local"
    if not local_dir.is_symlink():
        shutil.rmtree(local_dir / "iceberg", ignore_errors=True)


def merge_entry(source, target):
    """Copy source over target; directories merge and source wins on any other clash.

    Symlinks are copied as links, and one in target is replaced, so nothing is written through a link."""
    if source.is_dir() and not source.is_symlink():
        if target.is_symlink() or not target.is_dir():
            target.unlink(missing_ok=True)
            target.mkdir()
        for child in source.iterdir():
            merge_entry(child, target / child.name)
        shutil.copystat(source, target)
        return
    if target.is_dir() and not target.is_symlink():
        shutil.rmtree(target)
    else:
        target.unlink(missing_ok=True)
    shutil.copy2(source, target, follow_symlinks=False)


@contextmanager
def staged_replacement(target_dir, force=False):
    """Yield a staging dir that replaces target_dir on success and is discarded on failure."""
    if target_dir.exists() and not force:
        raise FileExistsError(f"{target_dir} already exists (use --force to replace it)")
    staging_dir = target_dir.with_name(target_dir.name + ".staging")
    shutil.rmtree(staging_dir, ignore_errors=True)
    try:
        yield staging_dir
    except BaseException:
        shutil.rmtree(staging_dir, ignore_errors=True)
        raise
    shutil.rmtree(target_dir, ignore_errors=True)
    staging_dir.rename(target_dir)
