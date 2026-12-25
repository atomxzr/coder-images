from pathlib import Path

import pytest

from coder_images.build import build_images
from coder_images.errors import CoderImagesError
from tests.fakes import FakeRunner

VERSION = "2026.12.25"


def make_image(root: Path, name: str) -> None:
    (root / name).mkdir()
    (root / name / "Dockerfile").write_text("FROM scratch\n", encoding="utf-8")


def build_command(root: Path, name: str) -> list[str]:
    return [
        "docker",
        "buildx",
        "build",
        "--load",
        "--platform",
        "linux/amd64",
        "--file",
        str(root / name / "Dockerfile"),
        "--tag",
        f"{name}:{VERSION}",
        str(root / name),
    ]


def test_default_build(tmp_path: Path) -> None:
    make_image(tmp_path, "base")
    runner = FakeRunner()

    build_images(tmp_path, images=["base"], version=VERSION, runner=runner)

    assert runner.required == ["docker"]
    assert runner.info_messages == [f"build base:{VERSION} (linux/amd64)"]
    assert runner.run_calls == [(build_command(tmp_path, "base"), None)]


def test_no_images_named_builds_all(tmp_path: Path) -> None:
    make_image(tmp_path, "node")
    make_image(tmp_path, "base")
    runner = FakeRunner()

    build_images(tmp_path, images=[], version=VERSION, runner=runner)

    assert [call for call, _ in runner.run_calls] == [
        build_command(tmp_path, "base"),
        build_command(tmp_path, "node"),
    ]


def test_pull_no_cache_and_platform(tmp_path: Path) -> None:
    make_image(tmp_path, "base")
    runner = FakeRunner()

    build_images(
        tmp_path,
        images=["base"],
        version=VERSION,
        runner=runner,
        platform="linux/amd64,linux/arm64",
        pull=True,
        no_cache=True,
    )

    command = runner.run_calls[0][0]
    assert command[4:6] == ["--platform", "linux/amd64,linux/arm64"]
    assert command[-3:] == ["--pull", "--no-cache", str(tmp_path / "base")]
    assert runner.info_messages == [f"build base:{VERSION} (linux/amd64,linux/arm64)"]


def test_explicit_images_keep_order_and_spaces(tmp_path: Path) -> None:
    make_image(tmp_path, "base")
    make_image(tmp_path, "my image")
    runner = FakeRunner()

    build_images(tmp_path, images=["my image", "base"], version=VERSION, runner=runner)

    assert [call for call, _ in runner.run_calls] == [
        build_command(tmp_path, "my image"),
        build_command(tmp_path, "base"),
    ]


@pytest.mark.parametrize("version", ["1.2", "2026.13.01", "0.26.11.19.2241"])
def test_invalid_version(tmp_path: Path, version: str) -> None:
    make_image(tmp_path, "base")
    runner = FakeRunner()

    with pytest.raises(CoderImagesError, match="invalid version"):
        build_images(tmp_path, images=["base"], version=version, runner=runner)

    assert runner.run_calls == []


@pytest.mark.parametrize(
    ("name", "message"),
    [("missing", "no Dockerfile in missing/"), ("../outside", "inside the repository")],
)
def test_bad_image_aborts_before_any_run(tmp_path: Path, name: str, message: str) -> None:
    root = tmp_path / "repo"
    root.mkdir()
    make_image(root, "base")
    make_image(tmp_path, "outside")
    runner = FakeRunner()

    with pytest.raises(CoderImagesError, match=message):
        build_images(root, images=["base", name], version=VERSION, runner=runner)

    assert runner.run_calls == []


def test_missing_docker(tmp_path: Path) -> None:
    make_image(tmp_path, "base")
    runner = FakeRunner()
    runner.missing.add("docker")

    with pytest.raises(CoderImagesError, match="missing command: docker"):
        build_images(tmp_path, images=["base"], version=VERSION, runner=runner)

    assert runner.run_calls == []
