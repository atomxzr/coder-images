from datetime import UTC, datetime, timedelta, timezone
from pathlib import Path

import pytest

from coder_images.errors import CoderImagesError
from coder_images.release import release
from tests.fakes import FakeRunner

VERSION = "2026.12.25"
NOW = datetime(2026, 12, 25, 12, tzinfo=UTC)
NOTES = "### Changed\n\n- add tmux"
CHANGELOG = f"# Changelog\n\n## [Unreleased]\n\n{NOTES}\n"
PROMOTED = f"# Changelog\n\n## [Unreleased]\n\n## [{VERSION}] - 2026-12-25\n\n{NOTES}\n"


@pytest.fixture
def root(tmp_path: Path) -> Path:
    path = tmp_path / "repo with space"
    path.mkdir()
    (path / "VERSION").write_bytes(b"2026.12.24\n")
    (path / "CHANGELOG.md").write_bytes(CHANGELOG.encode())
    return path


def git(root: Path, *args: str) -> list[str]:
    return ["git", "-C", str(root), *args]


def make_runner(
    root: Path,
    *,
    dry_run: bool = False,
    repository: int = 0,
    tags: tuple[str, ...] = (),
    existing: str | None = None,
    diff: int = 1,
) -> FakeRunner:
    runner = FakeRunner(dry_run=dry_run)
    runner.set_query(git(root, "rev-parse", "--git-dir"), returncode=repository)
    runner.set_query(git(root, "tag", "--list"), stdout="".join(f"{tag}\n" for tag in tags))
    if existing:
        runner.set_query(git(root, "rev-parse", "-q", "--verify", f"refs/tags/{existing}"))
    runner.set_query(
        git(root, "diff", "--cached", "--quiet", "--", "VERSION", "CHANGELOG.md"),
        returncode=diff,
    )
    return runner


def commands(runner: FakeRunner) -> list[list[str]]:
    return [args for args, _ in runner.run_calls]


def add(root: Path) -> list[str]:
    return git(root, "add", "VERSION", "CHANGELOG.md")


def commit(root: Path, version: str = VERSION) -> list[str]:
    return git(root, "commit", "-m", f"release {version}", "--", "VERSION", "CHANGELOG.md")


def tag(root: Path, version: str = VERSION, notes: str = NOTES) -> list[str]:
    # git's default cleanup would strip the "###" headings from the annotation.
    return git(
        root,
        "tag",
        "-a",
        f"v{version}",
        "--cleanup=whitespace",
        "-m",
        f"release {version}",
        "-m",
        notes,
    )


def assert_untouched(root: Path, runner: FakeRunner) -> None:
    assert (root / "VERSION").read_bytes() == b"2026.12.24\n"
    assert (root / "CHANGELOG.md").read_bytes() == CHANGELOG.encode()
    assert commands(runner) == []


def test_release_writes_commits_and_tags(root: Path) -> None:
    runner = make_runner(root)

    release(root, runner=runner, version=VERSION, now=NOW)

    assert (root / "VERSION").read_bytes() == b"2026.12.25\n"
    assert (root / "CHANGELOG.md").read_bytes() == PROMOTED.encode()
    assert commands(runner) == [add(root), commit(root), tag(root)]
    assert runner.info_messages == [f"release {VERSION}", f"tagged v{VERSION}"]


def test_changelog_keeps_crlf_and_notes_use_lf(root: Path) -> None:
    (root / "CHANGELOG.md").write_bytes(CHANGELOG.replace("\n", "\r\n").encode())
    runner = make_runner(root)

    release(root, runner=runner, version=VERSION, now=NOW)

    assert (root / "CHANGELOG.md").read_bytes() == PROMOTED.replace("\n", "\r\n").encode()
    assert commands(runner)[-1] == tag(root)


@pytest.mark.parametrize(
    ("tags", "version"),
    [
        ((), "2026.12.25"),
        (("v2026.12.24", "other"), "2026.12.25"),
        (("v2026.12.25",), "2026.12.25.1"),
        (("v2026.12.25", "v2026.12.25.1"), "2026.12.25.2"),
    ],
)
def test_automatic_version(root: Path, tags: tuple[str, ...], version: str) -> None:
    runner = make_runner(root, tags=tags)

    release(root, runner=runner, now=NOW)

    assert (root / "VERSION").read_bytes() == f"{version}\n".encode()
    assert commands(runner)[-1] == tag(root, version)


def test_automatic_version_uses_the_utc_date(root: Path) -> None:
    runner = make_runner(root)
    local = datetime(2026, 12, 26, 5, tzinfo=timezone(timedelta(hours=7)))

    release(root, runner=runner, now=local)

    assert commands(runner)[-1] == tag(root)


def test_equal_version_without_a_tag_is_allowed(root: Path) -> None:
    (root / "VERSION").write_bytes(b"2026.12.25\n")
    runner = make_runner(root, diff=0)

    release(root, runner=runner, version=VERSION, now=NOW)

    assert commands(runner) == [add(root), tag(root)]


@pytest.mark.parametrize("version", [None, VERSION])
def test_older_version_fails_before_writing(root: Path, version: str | None) -> None:
    (root / "VERSION").write_bytes(b"2026.12.26\n")
    runner = make_runner(root)

    with pytest.raises(CoderImagesError, match="older than VERSION 2026.12.26"):
        release(root, runner=runner, version=version, now=NOW)

    assert (root / "VERSION").read_bytes() == b"2026.12.26\n"
    assert (root / "CHANGELOG.md").read_bytes() == CHANGELOG.encode()
    assert commands(runner) == []


@pytest.mark.parametrize("version", ["", "1.2", "2026.13.01"])
def test_invalid_version_fails_before_writing(root: Path, version: str) -> None:
    runner = make_runner(root)

    with pytest.raises(CoderImagesError, match="invalid version"):
        release(root, runner=runner, version=version, now=NOW)

    assert_untouched(root, runner)


def test_existing_tag_fails_before_writing(root: Path) -> None:
    runner = make_runner(root, existing=f"v{VERSION}")

    with pytest.raises(CoderImagesError, match="tag v2026.12.25 already exists"):
        release(root, runner=runner, version=VERSION, now=NOW)

    assert_untouched(root, runner)


def test_non_git_directory_fails(root: Path) -> None:
    runner = make_runner(root, repository=128)

    with pytest.raises(CoderImagesError, match="not a git repository"):
        release(root, runner=runner, version=VERSION, now=NOW)

    assert_untouched(root, runner)


def test_failed_tag_listing_fails_before_writing(root: Path) -> None:
    runner = make_runner(root)
    runner.set_query(git(root, "tag", "--list"), returncode=128, stderr="broken\n")

    with pytest.raises(CoderImagesError, match="cannot list git tags: broken"):
        release(root, runner=runner, now=NOW)

    assert_untouched(root, runner)


@pytest.mark.parametrize("dry_run", [False, True])
def test_empty_unreleased_section_fails_before_writing(root: Path, dry_run: bool) -> None:
    content = b"# Changelog\n\n## [Unreleased]\n"
    (root / "CHANGELOG.md").write_bytes(content)
    runner = make_runner(root, dry_run=dry_run)

    with pytest.raises(CoderImagesError, match="no entries"):
        release(root, runner=runner, version=VERSION, now=NOW)

    assert (root / "VERSION").read_bytes() == b"2026.12.24\n"
    assert (root / "CHANGELOG.md").read_bytes() == content
    assert commands(runner) == []


@pytest.mark.parametrize("content", [None, b"\xff\xfe"])
def test_unreadable_changelog_fails_before_writing(root: Path, content: bytes | None) -> None:
    if content is None:
        (root / "CHANGELOG.md").unlink()
    else:
        (root / "CHANGELOG.md").write_bytes(content)
    runner = make_runner(root)

    with pytest.raises(CoderImagesError, match="cannot read .*CHANGELOG.md"):
        release(root, runner=runner, version=VERSION, now=NOW)

    assert (root / "VERSION").read_bytes() == b"2026.12.24\n"
    assert commands(runner) == []


@pytest.mark.parametrize("name", ["VERSION", "CHANGELOG.md"])
def test_failed_write_is_reported(root: Path, name: str, monkeypatch: pytest.MonkeyPatch) -> None:
    real_open = Path.open

    def failing_open(path: Path, mode: str = "r", *args: object, **kwargs: object) -> object:
        if path == root / name and "w" in mode:
            raise PermissionError("denied")
        return real_open(path, mode, *args, **kwargs)  # type: ignore[call-overload]

    monkeypatch.setattr(Path, "open", failing_open)
    runner = make_runner(root)

    with pytest.raises(CoderImagesError, match=f"cannot write .*{name}: denied"):
        release(root, runner=runner, version=VERSION, now=NOW)

    # The changelog is written last, so its entries survive for a second attempt.
    assert (root / "CHANGELOG.md").read_bytes() == CHANGELOG.encode()
    assert commands(runner) == []


def test_dry_run_changes_nothing(root: Path) -> None:
    runner = make_runner(root, dry_run=True)

    release(root, runner=runner, version=VERSION, now=NOW)

    assert (root / "VERSION").read_bytes() == b"2026.12.24\n"
    assert (root / "CHANGELOG.md").read_bytes() == CHANGELOG.encode()
    assert f"would write {VERSION} to {root / 'VERSION'}" in runner.info_messages
    assert runner.info_messages[-1] == f"would tag v{VERSION}"
    assert f"tagged v{VERSION}" not in runner.info_messages
    assert f"would promote [Unreleased] in {root / 'CHANGELOG.md'}" in runner.info_messages
    # FakeRunner records the tag command; CommandRunner only prints it in dry-run.
    assert commands(runner) == [tag(root)]
