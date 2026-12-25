"""The repository, its registry name and its image directories."""

import re
from collections.abc import Mapping, Sequence
from pathlib import Path

from coder_images.errors import CoderImagesError
from coder_images.runner import Runner

_GITHUB = "https://github.com/"
# A token or password in the remote must not reach image labels or printed commands.
_USERINFO = re.compile(r"^([A-Za-z][A-Za-z0-9+.-]*://)?[^/]*@")


def repo_root() -> Path:
    return Path(__file__).resolve().parent.parent


def origin_url(root: Path, *, runner: Runner) -> str | None:
    """Return the origin remote as an https://github.com/ URL, or None."""
    result = runner.query(["git", "-C", str(root), "remote", "get-url", "origin"])
    if result.returncode != 0:
        return None
    url = _USERINFO.sub(r"\1", result.stdout.rstrip("\r\n")).removesuffix(".git")
    for prefix in ("github.com:", _GITHUB, "ssh://github.com/"):
        url = url.removeprefix(prefix)
    return f"{_GITHUB}{url}"


def image_repo(
    root: Path, *, runner: Runner, env: Mapping[str, str], repo: str | None = None
) -> str:
    """Return the registry repository, for example ghcr.io/atomxzr/coder-images."""
    explicit = repo or env.get("IMAGE_REPO")
    if explicit:
        return explicit
    url = origin_url(root, runner=runner)
    if url is None:
        raise CoderImagesError("no origin remote; set IMAGE_REPO=ghcr.io/<owner>/<repo>")
    return f"ghcr.io/{url.removeprefix(_GITHUB)}".lower()


def _require_inside(root: Path, name: str) -> Path:
    directory = (root / name).resolve()
    if not directory.is_relative_to(root.resolve()):
        raise CoderImagesError(f"image path must stay inside the repository: {name}")
    return directory


def list_images(root: Path) -> list[str]:
    """Return the non-hidden top-level directories that have a Dockerfile."""
    names = sorted(
        path.name
        for path in root.iterdir()
        if not path.name.startswith(".") and (path / "Dockerfile").is_file()
    )
    for name in names:
        _require_inside(root, name)
    return names


def collect_images(root: Path, wanted: Sequence[str] = ()) -> list[str]:
    """Return the wanted images in the given order, or all images if none are wanted."""
    if not wanted:
        images = list_images(root)
        if not images:
            raise CoderImagesError("no images found")
        return images
    return [_image_name(root, argument) for argument in wanted]


def _image_name(root: Path, argument: str) -> str:
    """Turn a spelling such as ./base/ into the directory name used in image tags."""
    shown = argument.removesuffix("/")
    directory = _require_inside(root, shown)
    if not (directory / "Dockerfile").is_file():
        raise CoderImagesError(f"no Dockerfile in {shown}/")
    parts = directory.relative_to(root.resolve()).parts
    if len(parts) != 1:
        raise CoderImagesError(f"image must be a top-level directory: {argument}")
    return parts[0]
