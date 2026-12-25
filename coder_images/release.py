"""Start a release: update VERSION and CHANGELOG.md, commit them, and tag the commit."""

from datetime import UTC, datetime
from pathlib import Path

from coder_images.calver import next_version, parse_calver, read_version
from coder_images.changelog import promote_unreleased
from coder_images.errors import CoderImagesError
from coder_images.runner import Runner

_FILES = ("VERSION", "CHANGELOG.md")


def release(
    root: Path,
    *,
    runner: Runner,
    version: str | None = None,
    now: datetime | None = None,
) -> None:
    """Promote the Unreleased entries and tag the release commit vVERSION."""
    git = ["git", "-C", str(root)]
    if runner.query([*git, "rev-parse", "--git-dir"]).returncode != 0:
        raise CoderImagesError("not a git repository")

    current = read_version(root)
    if version is None:
        listed = runner.query([*git, "tag", "--list"])
        if listed.returncode != 0:
            raise CoderImagesError(f"cannot list git tags: {listed.stderr.strip()}")
        today = (now or datetime.now(UTC)).astimezone(UTC).date()
        target = next_version(today, listed.stdout.splitlines())
    else:
        target = parse_calver(version)

    if target < current:
        raise CoderImagesError(f"version {target} is older than VERSION {current}")
    tag = f"v{target}"
    if runner.query([*git, "rev-parse", "-q", "--verify", f"refs/tags/{tag}"]).returncode == 0:
        raise CoderImagesError(f"tag {tag} already exists")

    version_path, changelog_path = (root / name for name in _FILES)
    promoted = promote_unreleased(
        _read(changelog_path), version=str(target), release_date=target.release_date
    )
    runner.info(f"release {target}")

    if runner.dry_run:
        runner.info(f"would write {target} to {version_path}")
        runner.info(f"would promote [Unreleased] in {changelog_path}")
    else:
        # The changelog goes last: if a write fails, its entries are still there to release.
        _write(version_path, f"{target}\n")
        _write(changelog_path, promoted.text)
        runner.run([*git, "add", *_FILES])
        if runner.query([*git, "diff", "--cached", "--quiet", "--", *_FILES]).returncode != 0:
            runner.run([*git, "commit", "-m", f"release {target}", "--", *_FILES])

    # git's default cleanup drops lines starting with "#", which would lose the "###" headings.
    runner.run(
        [*git, "tag", "-a", tag, "--cleanup=whitespace"]
        + ["-m", f"release {target}", "-m", promoted.notes]
    )
    runner.info(f"would tag {tag}" if runner.dry_run else f"tagged {tag}")


def _read(path: Path) -> str:
    """Read without translating line endings."""
    try:
        with path.open(encoding="utf-8", newline="") as file:
            return file.read()
    except (OSError, UnicodeDecodeError) as error:
        raise CoderImagesError(f"cannot read {path}: {error}") from None


def _write(path: Path, text: str) -> None:
    """Write without translating line endings."""
    try:
        with path.open("w", encoding="utf-8", newline="") as file:
            file.write(text)
    except OSError as error:
        raise CoderImagesError(f"cannot write {path}: {error}") from None
