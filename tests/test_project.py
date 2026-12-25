import os
from pathlib import Path

import pytest

from coder_images.errors import CoderImagesError
from coder_images.project import collect_images, image_repo, list_images, origin_url, repo_root
from tests.fakes import FakeRunner

NO_ORIGIN = "no origin remote; set IMAGE_REPO=ghcr.io/<owner>/<repo>"


def runner_with_origin(root: Path, remote: str) -> FakeRunner:
    runner = FakeRunner()
    runner.set_query(["git", "-C", str(root), "remote", "get-url", "origin"], stdout=f"{remote}\n")
    return runner


def add_image(root: Path, name: str) -> None:
    (root / name).mkdir()
    (root / name / "Dockerfile").write_text("FROM scratch\n", encoding="utf-8")


def test_repo_root_contains_the_package() -> None:
    assert (repo_root() / "coder_images" / "project.py").is_file()


@pytest.mark.parametrize(
    "remote",
    [
        "git@github.com:Owner/Repo.git",
        "https://github.com/Owner/Repo.git",
        "ssh://git@github.com/Owner/Repo.git",
    ],
)
def test_origin_url_normalizes_github_remotes(tmp_path: Path, remote: str) -> None:
    runner = runner_with_origin(tmp_path, remote)

    assert origin_url(tmp_path, runner=runner) == "https://github.com/Owner/Repo"


def test_origin_url_without_remote(tmp_path: Path) -> None:
    assert origin_url(tmp_path, runner=FakeRunner()) is None


def test_image_repo_prefers_the_argument(tmp_path: Path) -> None:
    env = {"IMAGE_REPO": "ghcr.io/env/repo"}

    result = image_repo(tmp_path, runner=FakeRunner(), env=env, repo="Example.com/Arg")

    assert result == "Example.com/Arg"


def test_image_repo_uses_the_environment(tmp_path: Path) -> None:
    env = {"IMAGE_REPO": "Example.com/Env"}

    assert image_repo(tmp_path, runner=FakeRunner(), env=env) == "Example.com/Env"


def test_image_repo_derives_from_origin(tmp_path: Path) -> None:
    runner = runner_with_origin(tmp_path, "git@github.com:Owner/Repo.git")

    result = image_repo(tmp_path, runner=runner, env={"IMAGE_REPO": ""})

    assert result == "ghcr.io/owner/repo"


def test_image_repo_without_origin(tmp_path: Path) -> None:
    with pytest.raises(CoderImagesError) as caught:
        image_repo(tmp_path, runner=FakeRunner(), env={})

    assert str(caught.value) == NO_ORIGIN


def test_list_images_finds_top_level_image_directories(tmp_path: Path) -> None:
    add_image(tmp_path, "zeta")
    add_image(tmp_path, "alpha")
    add_image(tmp_path, ".hidden")
    (tmp_path / "empty").mkdir()
    (tmp_path / "empty" / "nested").mkdir()
    add_image(tmp_path / "empty" / "nested", "deep")
    (tmp_path / "Dockerfile").write_text("FROM scratch\n", encoding="utf-8")
    (tmp_path / "file").write_text("", encoding="utf-8")

    assert list_images(tmp_path) == ["alpha", "zeta"]


def test_collect_images_defaults_to_all(tmp_path: Path) -> None:
    add_image(tmp_path, "b")
    add_image(tmp_path, "a")

    assert collect_images(tmp_path) == ["a", "b"]


def test_collect_images_preserves_order_and_duplicates(tmp_path: Path) -> None:
    add_image(tmp_path, "a")
    add_image(tmp_path, "with space")

    result = collect_images(tmp_path, ["with space/", "a", "with space"])

    assert result == ["with space", "a", "with space"]


def test_collect_images_missing_dockerfile(tmp_path: Path) -> None:
    add_image(tmp_path, "a")

    with pytest.raises(CoderImagesError) as caught:
        collect_images(tmp_path, ["a", "missing"])

    assert str(caught.value) == "no Dockerfile in missing/"


def test_collect_images_none_found(tmp_path: Path) -> None:
    with pytest.raises(CoderImagesError, match="^no images found$"):
        collect_images(tmp_path)


@pytest.mark.parametrize("has_dockerfile", [False, True])
def test_collect_images_rejects_escape(tmp_path: Path, has_dockerfile: bool) -> None:
    root = tmp_path / "repo"
    root.mkdir()
    if has_dockerfile:
        add_image(tmp_path, "escape")

    with pytest.raises(CoderImagesError) as caught:
        collect_images(root, ["../escape"])

    assert str(caught.value) == "image path must stay inside the repository: ../escape"


WINDOWS_ONLY = pytest.mark.skipif(os.sep != "\\", reason="backslash is not a separator")


@pytest.mark.parametrize(
    "argument",
    [
        "./base",
        "./base/",
        "base//",
        "other/../base",
        pytest.param("base\\", marks=WINDOWS_ONLY),
        pytest.param(".\\base", marks=WINDOWS_ONLY),
        pytest.param(".\\base\\", marks=WINDOWS_ONLY),
    ],
)
def test_collect_images_names_the_directory(tmp_path: Path, argument: str) -> None:
    add_image(tmp_path, "base")

    assert collect_images(tmp_path, [argument, "base"]) == ["base", "base"]


@pytest.mark.parametrize("suffix", ["", os.sep])
def test_collect_images_accepts_an_absolute_path(tmp_path: Path, suffix: str) -> None:
    add_image(tmp_path, "base")

    assert collect_images(tmp_path, [f"{tmp_path / 'base'}{suffix}"]) == ["base"]


@pytest.mark.parametrize("argument", ["group/nested", "."])
def test_collect_images_rejects_non_top_level(tmp_path: Path, argument: str) -> None:
    (tmp_path / "group").mkdir()
    add_image(tmp_path / "group", "nested")
    (tmp_path / "Dockerfile").write_text("FROM scratch\n", encoding="utf-8")

    with pytest.raises(CoderImagesError) as caught:
        collect_images(tmp_path, [argument])

    assert str(caught.value) == f"image must be a top-level directory: {argument}"


@pytest.mark.parametrize(
    "remote",
    [
        "https://s3cret@github.com/Owner/Repo.git",
        "https://user:s3cret@github.com/Owner/Repo",
        "https://user:s3c@ret@github.com/Owner/Repo.git",
        "ssh://git:s3cret@github.com/Owner/Repo.git",
    ],
)
def test_origin_url_drops_credentials(tmp_path: Path, remote: str) -> None:
    runner = runner_with_origin(tmp_path, remote)

    assert origin_url(tmp_path, runner=runner) == "https://github.com/Owner/Repo"


def test_origin_url_drops_credentials_for_other_hosts(tmp_path: Path) -> None:
    runner = runner_with_origin(tmp_path, "https://user:s3cret@example.com/Owner/Repo.git")

    url = origin_url(tmp_path, runner=runner)

    assert url is not None
    assert "s3cret" not in url
