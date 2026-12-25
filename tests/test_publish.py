import io
import subprocess
from collections.abc import Mapping, Sequence
from datetime import UTC, datetime, timedelta, timezone
from pathlib import Path

import pytest

from coder_images.errors import CoderImagesError
from coder_images.publish import publish_images
from coder_images.runner import CommandRunner
from tests.fakes import FakeRunner

REPO = "ghcr.io/atomxzr/coder-images"
VERSION = "2026.12.25"
NOW = datetime(2026, 11, 19, 22, 41, tzinfo=UTC)
NO_TOKEN = "no GHCR_TOKEN or GITHUB_TOKEN set; using the existing docker login"


class NoGitRunner(FakeRunner):
    def query(self, args: Sequence[str]) -> subprocess.CompletedProcess[str]:
        raise CoderImagesError("missing command: git")


@pytest.fixture
def root(tmp_path: Path) -> Path:
    (tmp_path / "base").mkdir()
    (tmp_path / "base" / "Dockerfile").write_text("FROM scratch\n", encoding="utf-8")
    return tmp_path


def git_runner(root: Path) -> FakeRunner:
    runner = FakeRunner()
    runner.set_query(["git", "-C", str(root), "rev-parse", "--short", "HEAD"], stdout="abc1234\n")
    runner.set_query(
        ["git", "-C", str(root), "remote", "get-url", "origin"],
        stdout="git@github.com:AtomXZR/coder-images.git\n",
    )
    return runner


def publish(
    root: Path,
    runner: FakeRunner,
    env: Mapping[str, str] | None = None,
    *,
    kind: str | None = None,
) -> None:
    publish_images(
        root,
        images=["base"],
        version=VERSION,
        env=env or {},
        runner=runner,
        kind=kind,
        now=NOW,
    )


def build_command(
    root: Path, *, revision: str = "abc1234", source: bool = True, kind: str | None = None
) -> list[str]:
    command = ["docker", "buildx", "build", "--push", "--platform", "linux/amd64"]
    command += ["--file", str(root / "base" / "Dockerfile")]
    command += ["--label", f"org.opencontainers.image.version={VERSION}"]
    command += ["--label", f"org.opencontainers.image.revision={revision}"]
    command += ["--label", "org.opencontainers.image.created=2026-11-19T22:41:00Z"]
    if source:
        url = "https://github.com/AtomXZR/coder-images"
        command += ["--label", f"org.opencontainers.image.source={url}"]
    command += ["--tag", f"{REPO}:base-{VERSION}", "--tag", f"{REPO}:base-2026.12"]
    command += ["--tag", f"{REPO}:base-latest"]
    if kind:
        command += ["--tag", f"{REPO}:base-{kind}"]
    return [*command, str(root / "base")]


def login_command(user: str) -> list[str]:
    return ["docker", "login", "ghcr.io", "-u", user, "--password-stdin"]


def test_logs_in_and_pushes(root: Path) -> None:
    runner = git_runner(root)
    env = {"GHCR_TOKEN": "secret", "GITHUB_TOKEN": "other", "GHCR_USER": "alice"}

    publish(root, runner, env, kind="stable")

    assert runner.required == ["docker"]
    assert runner.run_calls == [
        (login_command("alice"), "secret"),
        (build_command(root, kind="stable"), None),
    ]
    assert runner.info_messages == [
        "login ghcr.io as alice",
        f"publish base:{VERSION} -> {REPO} (linux/amd64)",
        f"  {REPO}:base-{VERSION}",
        f"  {REPO}:base-2026.12",
        f"  {REPO}:base-latest",
        f"  {REPO}:base-stable",
    ]


@pytest.mark.parametrize(
    ("env", "token", "user"),
    [
        ({"GITHUB_TOKEN": "gh", "GITHUB_ACTOR": "bob"}, "gh", "bob"),
        ({"GHCR_TOKEN": "", "GITHUB_TOKEN": "gh", "GHCR_USER": ""}, "gh", "token"),
        ({"GHCR_TOKEN": "secret"}, "secret", "token"),
    ],
)
def test_token_and_user_fallbacks(root: Path, env: dict[str, str], token: str, user: str) -> None:
    runner = git_runner(root)

    publish(root, runner, env)

    assert runner.run_calls[0] == (login_command(user), token)


@pytest.mark.parametrize("env", [{}, {"GHCR_TOKEN": "", "GITHUB_TOKEN": ""}])
def test_without_token_reuses_docker_login(root: Path, env: dict[str, str]) -> None:
    runner = git_runner(root)

    publish(root, runner, env)

    assert runner.run_calls == [(build_command(root), None)]
    assert runner.info_messages[0] == NO_TOKEN


def test_empty_kind_and_no_git_metadata(root: Path) -> None:
    runner = FakeRunner()

    publish(root, runner, {"IMAGE_REPO": REPO}, kind="")

    assert runner.run_calls == [(build_command(root, revision="unknown", source=False), None)]


def test_git_unavailable(root: Path) -> None:
    runner = NoGitRunner()

    publish(root, runner, {"IMAGE_REPO": REPO})

    assert runner.run_calls == [(build_command(root, revision="unknown", source=False), None)]


def test_repo_platform_and_created_in_utc(root: Path) -> None:
    runner = git_runner(root)

    publish_images(
        root,
        images=[],
        version=VERSION,
        env={"GHCR_TOKEN": "secret"},
        runner=runner,
        platform="linux/arm64",
        repo="registry.example/me/images",
        now=NOW.astimezone(timezone(timedelta(hours=7))),
    )

    assert runner.run_calls[0][0][2] == "registry.example"
    command = runner.run_calls[1][0]
    assert command[4:6] == ["--platform", "linux/arm64"]
    assert "org.opencontainers.image.created=2026-11-19T22:41:00Z" in command
    assert f"registry.example/me/images:base-{VERSION}" in command


def test_dry_run_never_prints_token(root: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    launched: list[str] = []

    def no_process(args: list[str], **_: object) -> subprocess.CompletedProcess[str]:
        launched.append(args[0])
        return subprocess.CompletedProcess(args, 1, "", "")

    monkeypatch.setattr("coder_images.runner.shutil.which", lambda name: name)
    monkeypatch.setattr("coder_images.runner.subprocess.run", no_process)
    stderr = io.StringIO()

    publish_images(
        root,
        images=["base"],
        version=VERSION,
        env={"GHCR_TOKEN": "secret", "IMAGE_REPO": REPO},
        runner=CommandRunner(dry_run=True, stderr=stderr),
        now=NOW,
    )

    assert "+ docker login ghcr.io -u token --password-stdin" in stderr.getvalue()
    assert "secret" not in stderr.getvalue()
    assert launched == ["git", "git"]


@pytest.mark.parametrize(
    ("version", "image", "missing", "message"),
    [
        ("2026.13.01", "base", False, "invalid version"),
        (VERSION, "base", True, "missing command: docker"),
        (VERSION, "nope", False, "no Dockerfile in nope/"),
    ],
)
def test_fails_before_running_docker(
    root: Path, version: str, image: str, missing: bool, message: str
) -> None:
    runner = git_runner(root)
    if missing:
        runner.missing.add("docker")

    with pytest.raises(CoderImagesError, match=message):
        publish_images(
            root,
            images=[image],
            version=version,
            env={"GHCR_TOKEN": "secret"},
            runner=runner,
        )

    assert runner.run_calls == []
