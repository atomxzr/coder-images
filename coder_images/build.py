"""Build images locally as <image>:<version>."""

from collections.abc import Sequence
from pathlib import Path

from coder_images.calver import parse_calver
from coder_images.project import collect_images
from coder_images.runner import Runner


def build_images(
    root: Path,
    *,
    images: Sequence[str],
    version: str,
    runner: Runner,
    platform: str = "linux/amd64",
    pull: bool = False,
    no_cache: bool = False,
) -> None:
    """Build the named images, or all images if none are named."""
    runner.require("docker")
    parse_calver(version)
    for image in collect_images(root, images):
        runner.info(f"build {image}:{version} ({platform})")
        command = ["docker", "buildx", "build", "--load", "--platform", platform]
        command += ["--file", str(root / image / "Dockerfile"), "--tag", f"{image}:{version}"]
        if pull:
            command.append("--pull")
        if no_cache:
            command.append("--no-cache")
        command.append(str(root / image))
        runner.run(command)
