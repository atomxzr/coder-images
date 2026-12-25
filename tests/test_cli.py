import runpy
import sys
from collections.abc import Sequence
from pathlib import Path
from typing import Any

import pytest

from coder_images import cli
from coder_images.errors import CoderImagesError, CommandFailedError
from coder_images.project import repo_root
from coder_images.runner import CommandRunner

VERSION = "2026.12.26.1"
OPERATIONS = ("build_images", "publish_images", "release")

Calls = list[tuple[str, Path, dict[str, Any]]]


@pytest.fixture
def calls(monkeypatch: pytest.MonkeyPatch, tmp_path: Path) -> Calls:
    """Replace the operations so that no test can reach docker or git."""
    recorded: Calls = []

    def fake(name: str) -> Any:
        def operation(root: Path, **kwargs: Any) -> None:
            recorded.append((name, root, kwargs))

        return operation

    for name in OPERATIONS:
        monkeypatch.setattr(cli, name, fake(name))
    (tmp_path / "VERSION").write_bytes(b"2026.12.25\n")
    return recorded


def fail_with(monkeypatch: pytest.MonkeyPatch, error: Exception) -> None:
    def operation(root: Path, **kwargs: Any) -> None:
        raise error

    monkeypatch.setattr(cli, "build_images", operation)


@pytest.mark.parametrize("command", ["build", "publish"])
def test_platform_defaults(command: str) -> None:
    args = cli.build_parser().parse_args([command])
    assert args.platform == "linux/amd64"
    assert args.images == []
    assert args.version is None
    assert args.dry_run is False


def test_release_defaults() -> None:
    args = cli.build_parser().parse_args(["release"])
    assert args.version is None
    assert args.dry_run is False


@pytest.mark.parametrize(
    ("command", "flag"),
    [
        *((c, f) for c in ["version", "build", "publish", "release"] for f in ["-r", "--release"]),
        *(("release", f) for f in ["-t", "--tag", "--image", "-m", "--message"]),
        ("release", "--changelog"),
        ("release", "--no-commit"),
    ],
)
def test_removed_options_are_rejected(
    calls: Calls, tmp_path: Path, command: str, flag: str
) -> None:
    with pytest.raises(SystemExit) as exit_info:
        cli.main([command, flag, "1"], root=tmp_path, env={})
    assert exit_info.value.code == 2
    assert calls == []


def test_latest_command_is_rejected(capsys: pytest.CaptureFixture[str]) -> None:
    with pytest.raises(SystemExit) as exit_info:
        cli.build_parser().parse_args(["latest"])
    assert exit_info.value.code == 2
    assert "invalid choice" in capsys.readouterr().err


@pytest.mark.parametrize("command", ["build", "publish", "release"])
@pytest.mark.parametrize("flag", ["-V", "--version"])
def test_version_flag(command: str, flag: str) -> None:
    assert cli.build_parser().parse_args([command, flag, VERSION]).version == VERSION


@pytest.mark.parametrize("command", ["build", "publish"])
@pytest.mark.parametrize("flag", ["-p", "--platform"])
def test_platform_flag(command: str, flag: str) -> None:
    assert cli.build_parser().parse_args([command, flag, "linux/arm64"]).platform == "linux/arm64"


@pytest.mark.parametrize("flag", ["-t", "--tag"])
def test_kind_flag(flag: str) -> None:
    assert cli.build_parser().parse_args(["publish", flag, "stable"]).kind == "stable"


@pytest.mark.parametrize("command", ["build", "publish"])
def test_images_after_double_dash(command: str) -> None:
    assert cli.build_parser().parse_args([command, "--", "a", "b"]).images == ["a", "b"]


@pytest.mark.parametrize(
    ("argv", "images"),
    [
        (["a", "b", "a"], ["a", "b", "a"]),
        (["a", "--dry-run", "b"], ["a", "b"]),
        (["--dry-run", "--", "a", "-b"], ["a", "-b"]),
        (["a", "--dry-run", "--", "b"], ["a", "b"]),
    ],
)
def test_images_keep_order_around_options(
    calls: Calls, tmp_path: Path, argv: list[str], images: list[str]
) -> None:
    assert cli.main(["build", *argv], root=tmp_path, env={}) == 0
    assert calls[0][2]["images"] == images


@pytest.mark.parametrize(
    "argv",
    [
        ["build", "a", "--bogus"],
        ["build", "--no-c"],
        ["version", "extra"],
        ["version", "--", "extra"],
        ["release", "extra"],
        ["release", "--dry"],
        [],
    ],
)
def test_unknown_arguments_are_rejected(
    calls: Calls, tmp_path: Path, argv: Sequence[str], capsys: pytest.CaptureFixture[str]
) -> None:
    with pytest.raises(SystemExit) as exit_info:
        cli.main(argv, root=tmp_path, env={})
    assert exit_info.value.code == 2
    assert "error:" in capsys.readouterr().err
    assert calls == []


def test_version_prints_only_the_version(
    calls: Calls, tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    assert cli.main(["version"], root=tmp_path, env={"RELEASE_NUMBER": "9"}) == 0
    captured = capsys.readouterr()
    assert captured.out == "2026.12.25\n"
    assert captured.err == ""


@pytest.mark.parametrize("command", ["build", "publish"])
def test_version_comes_from_the_version_file(calls: Calls, tmp_path: Path, command: str) -> None:
    assert cli.main([command], root=tmp_path, env={"RELEASE_NUMBER": "9"}) == 0
    assert calls[0][2]["version"] == "2026.12.25"


@pytest.mark.parametrize("command", ["version", "build", "publish"])
def test_missing_version_file_is_an_error(
    calls: Calls, tmp_path: Path, command: str, capsys: pytest.CaptureFixture[str]
) -> None:
    (tmp_path / "VERSION").unlink()
    assert cli.main([command], root=tmp_path, env={}) == 1
    assert capsys.readouterr().err.startswith("error: missing VERSION file: ")
    assert calls == []


def test_environment_defaults_to_the_process_environment(
    calls: Calls, tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.setenv("IMAGE_REPO", "ghcr.io/me/images")
    assert cli.main(["publish"], root=tmp_path) == 0
    assert calls[0][2]["env"]["IMAGE_REPO"] == "ghcr.io/me/images"


def test_root_defaults_to_the_repository(calls: Calls) -> None:
    assert cli.main(["build", "-V", VERSION], env={}) == 0
    assert calls[0][1] == repo_root()


def test_build_dispatch(calls: Calls, tmp_path: Path) -> None:
    argv = ["build", "-V", VERSION, "-p", "linux/arm64", "--pull", "--no-cache", "--dry-run", "a"]
    assert cli.main(argv, root=tmp_path, env={}) == 0
    ((name, root, kwargs),) = calls
    runner = kwargs.pop("runner")
    assert isinstance(runner, CommandRunner)
    assert runner.dry_run is True
    assert (name, root) == ("build_images", tmp_path)
    assert kwargs == {
        "images": ["a"],
        "version": VERSION,
        "platform": "linux/arm64",
        "pull": True,
        "no_cache": True,
    }


def test_publish_dispatch(calls: Calls, tmp_path: Path) -> None:
    env = {"GHCR_TOKEN": "secret"}
    argv = ["publish", "-V", VERSION, "-t", "stable", "--repo", "ghcr.io/me/images", "a"]
    assert cli.main(argv, root=tmp_path, env=env) == 0
    ((name, root, kwargs),) = calls
    assert kwargs.pop("runner").dry_run is False
    assert (name, root) == ("publish_images", tmp_path)
    assert kwargs == {
        "images": ["a"],
        "version": VERSION,
        "env": env,
        "platform": "linux/amd64",
        "kind": "stable",
        "repo": "ghcr.io/me/images",
    }


@pytest.mark.parametrize("flag", ["-V", "--version"])
def test_release_dispatch(calls: Calls, tmp_path: Path, flag: str) -> None:
    argv = ["release", flag, "2026.12.25", "--dry-run"]
    assert cli.main(argv, root=tmp_path, env={}) == 0
    ((name, root, kwargs),) = calls
    assert kwargs.pop("runner").dry_run is True
    assert (name, root) == ("release", tmp_path)
    assert kwargs == {"version": "2026.12.25"}


def test_release_without_a_version(calls: Calls, tmp_path: Path) -> None:
    assert cli.main(["release"], root=tmp_path, env={}) == 0
    assert calls[0][2]["version"] is None
    assert calls[0][2]["runner"].dry_run is False


def test_expected_error(
    calls: Calls,
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
    capsys: pytest.CaptureFixture[str],
) -> None:
    fail_with(monkeypatch, CoderImagesError("boom"))
    assert cli.main(["build"], root=tmp_path, env={}) == 1
    captured = capsys.readouterr()
    assert captured.err == "error: boom\n"
    assert captured.out == ""


@pytest.mark.parametrize(("returncode", "status"), [(7, 7), (-9, 137)])
def test_failed_command_returns_its_exit_code(
    calls: Calls,
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
    capsys: pytest.CaptureFixture[str],
    returncode: int,
    status: int,
) -> None:
    fail_with(monkeypatch, CommandFailedError(["docker", "build"], returncode))
    assert cli.main(["build"], root=tmp_path, env={}) == status
    expected = f"error: command failed with exit code {returncode}: docker build\n"
    assert capsys.readouterr().err == expected


def test_system_error_has_no_traceback(
    calls: Calls,
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
    capsys: pytest.CaptureFixture[str],
) -> None:
    fail_with(monkeypatch, PermissionError("denied"))
    assert cli.main(["build"], root=tmp_path, env={}) == 1
    assert capsys.readouterr().err == "error: denied\n"


def test_undecodable_version_file_is_an_error(
    calls: Calls, tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    (tmp_path / "VERSION").write_bytes(b"\xff\xfe")
    assert cli.main(["version"], root=tmp_path, env={}) == 1
    assert capsys.readouterr().err.startswith("error: ")


@pytest.mark.parametrize(
    ("command", "flags"),
    [
        ("build", ["-V", "--version", "-p", "--platform"]),
        ("publish", ["-V", "--version", "-p", "--platform", "-t", "--tag", "--repo"]),
        ("release", ["-V", "--version"]),
    ],
)
def test_empty_option_values_are_rejected(
    calls: Calls,
    tmp_path: Path,
    command: str,
    flags: list[str],
    capsys: pytest.CaptureFixture[str],
) -> None:
    for flag in flags:
        with pytest.raises(SystemExit) as exit_info:
            cli.main([command, flag, ""], root=tmp_path, env={})
        assert exit_info.value.code == 2, flag
        captured = capsys.readouterr()
        assert "value must not be empty" in captured.err, flag
        assert captured.out == ""
    assert calls == []


def test_empty_environment_variables_fall_back(calls: Calls, tmp_path: Path) -> None:
    env = {"IMAGE_REPO": "", "GHCR_TOKEN": ""}
    assert cli.main(["publish"], root=tmp_path, env=env) == 0
    assert calls[0][2]["version"] == "2026.12.25"
    assert calls[0][2]["repo"] is None


def test_interrupt_exits_130_without_traceback(
    calls: Calls,
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
    capsys: pytest.CaptureFixture[str],
) -> None:
    def interrupt(root: Path, **kwargs: Any) -> None:
        raise KeyboardInterrupt

    monkeypatch.setattr(cli, "build_images", interrupt)
    assert cli.main(["build"], root=tmp_path, env={}) == 130
    assert capsys.readouterr().err == ""


@pytest.mark.parametrize("command", [[], ["build"], ["publish"], ["release"]])
def test_help(command: list[str], capsys: pytest.CaptureFixture[str]) -> None:
    with pytest.raises(SystemExit) as exit_info:
        cli.main([*command, "--help"])
    assert exit_info.value.code == 0
    assert "usage: coder-images" in capsys.readouterr().out


def test_module_entry_point(
    monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]
) -> None:
    monkeypatch.setattr(sys, "argv", ["coder_images", "--help"])
    with pytest.raises(SystemExit) as exit_info:
        runpy.run_module("coder_images", run_name="__main__")
    assert exit_info.value.code == 0
    assert "usage: coder-images" in capsys.readouterr().out


def test_publish_help_names_the_moving_tags(
    monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]
) -> None:
    monkeypatch.setenv("COLUMNS", "500")
    with pytest.raises(SystemExit):
        cli.main(["publish", "--help"])
    output = " ".join(capsys.readouterr().out.split())
    assert "move the <repo>:<image>-YYYY.MM and <repo>:<image>-latest tags" in output
