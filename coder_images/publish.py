"""Build and push images to a registry."""

from collections.abc import Mapping, Sequence
from datetime import UTC, datetime
from pathlib import Path

from coder_images.calver import parse_calver
from coder_images.errors import CoderImagesError
from coder_images.project import collect_images, image_repo, origin_url
from coder_images.runner import Runner


def publish_images(
    root: Path,
    *,
    images: Sequence[str],
    version: str,
    env: Mapping[str, str],
    runner: Runner,
    platform: str = "linux/amd64",
    kind: str | None = None,
    repo: str | None = None,
    now: datetime | None = None,
) -> None:
    """Push each image with its version, month and latest tags, plus the kind tag if given."""
    runner.require("docker")
    month = parse_calver(version).month_tag
    repository = image_repo(root, runner=runner, env=env, repo=repo)
    selected = collect_images(root, images)
    _login(repository, env=env, runner=runner)

    revision = _revision(root, runner=runner)
    created = (now or datetime.now(UTC)).astimezone(UTC).strftime("%Y-%m-%dT%H:%M:%SZ")
    labels = [
        f"org.opencontainers.image.version={version}",
        f"org.opencontainers.image.revision={revision}",
        f"org.opencontainers.image.created={created}",
    ]
    source = _source_url(root, runner=runner)
    if source:
        labels.append(f"org.opencontainers.image.source={source}")

    for image in selected:
        tags = [f"{repository}:{image}-{tag}" for tag in (version, month, "latest")]
        if kind:
            tags.append(f"{repository}:{image}-{kind}")

        runner.info(f"publish {image}:{version} -> {repository} ({platform})")
        for tag in tags:
            runner.info(f"  {tag}")

        command = ["docker", "buildx", "build", "--push", "--platform", platform]
        command += ["--file", str(root / image / "Dockerfile")]
        for label in labels:
            command += ["--label", label]
        for tag in tags:
            command += ["--tag", tag]
        command.append(str(root / image))
        runner.run(command)


def _login(repository: str, *, env: Mapping[str, str], runner: Runner) -> None:
    """Log in with a token if one is set. The token is only ever passed on stdin."""
    token = env.get("GHCR_TOKEN") or env.get("GITHUB_TOKEN")
    if not token:
        runner.info("no GHCR_TOKEN or GITHUB_TOKEN set; using the existing docker login")
        return
    host = repository.split("/", 1)[0]
    user = env.get("GHCR_USER") or env.get("GITHUB_ACTOR") or "token"
    runner.info(f"login {host} as {user}")
    runner.run(["docker", "login", host, "-u", user, "--password-stdin"], stdin=token)


def _revision(root: Path, *, runner: Runner) -> str:
    """Return the short commit hash, or "unknown" without git or a commit."""
    try:
        result = runner.query(["git", "-C", str(root), "rev-parse", "--short", "HEAD"])
    except CoderImagesError:
        return "unknown"
    return result.stdout.strip() if result.returncode == 0 else "unknown"


def _source_url(root: Path, *, runner: Runner) -> str | None:
    """Return the origin URL, or None without git or an origin remote."""
    try:
        return origin_url(root, runner=runner)
    except CoderImagesError:
        return None
