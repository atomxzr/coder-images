"""The command line: one subcommand per task."""

import argparse
import os
import sys
from collections.abc import Mapping, Sequence
from pathlib import Path

from coder_images.build import build_images
from coder_images.calver import read_version
from coder_images.errors import CoderImagesError, CommandFailedError
from coder_images.project import repo_root
from coder_images.publish import publish_images
from coder_images.release import release
from coder_images.runner import CommandRunner

_PUBLISH_EPILOG = (
    "Login uses GHCR_TOKEN or GITHUB_TOKEN when set; otherwise the existing docker login "
    "is reused. GHCR_USER (or GITHUB_ACTOR) names the registry user."
)


def _value(text: str) -> str:
    """Reject an empty option value instead of treating the option as unset."""
    if not text:
        raise argparse.ArgumentTypeError("value must not be empty")
    return text


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(
        prog="coder-images",
        description="Build, publish and release the Coder workspace images.",
        allow_abbrev=False,
    )
    commands = parser.add_subparsers(dest="command", metavar="command", required=True)

    def add_command(
        name: str, summary: str, description: str, epilog: str | None = None
    ) -> argparse.ArgumentParser:
        return commands.add_parser(
            name, help=summary, description=description, epilog=epilog, allow_abbrev=False
        )

    add_command(
        "version",
        "print the current version",
        "Print the version in the VERSION file, for example 2026.12.25.",
    )

    build = add_command(
        "build",
        "build images locally",
        "Build every directory with a Dockerfile, or only the named images, "
        "tagged <image>:<version> for local use.",
    )
    _add_images(build)
    _add_version_options(build)
    _add_platform(build)
    build.add_argument("--pull", action="store_true", help="always pull the base image")
    build.add_argument("--no-cache", action="store_true", help="build without cache")
    _add_dry_run(build)

    publish = add_command(
        "publish",
        "build and push images to a registry",
        "Push each image as <repo>:<image>-<version> and move the "
        "<repo>:<image>-YYYY.MM and <repo>:<image>-latest tags. The repository defaults "
        "to ghcr.io/<owner>/<repo> from the origin remote; set IMAGE_REPO or pass --repo "
        "to change it.",
        _PUBLISH_EPILOG,
    )
    _add_images(publish)
    publish.add_argument(
        "-t",
        "--tag",
        type=_value,
        dest="kind",
        metavar="KIND",
        help="also move <repo>:<image>-<kind>",
    )
    publish.add_argument(
        "--repo", type=_value, help="registry repository, for example ghcr.io/me/images"
    )
    _add_version_options(publish)
    _add_platform(publish)
    _add_dry_run(publish)

    start = add_command(
        "release",
        "update VERSION and CHANGELOG.md and tag the commit",
        "Move the [Unreleased] entries of CHANGELOG.md under the new version, write VERSION, "
        "commit both files, and create the annotated tag vVERSION. Nothing is pushed.",
    )
    start.add_argument(
        "-V",
        "--version",
        type=_value,
        metavar="V",
        help="version to release (default: next free version for today, UTC)",
    )
    _add_dry_run(start)

    return parser


def _add_images(parser: argparse.ArgumentParser) -> None:
    parser.add_argument("images", nargs="*", metavar="image", help="image directories")


def _add_version_options(parser: argparse.ArgumentParser) -> None:
    parser.add_argument(
        "-V", "--version", type=_value, metavar="V", help="version instead of VERSION"
    )


def _add_platform(parser: argparse.ArgumentParser) -> None:
    parser.add_argument(
        "-p",
        "--platform",
        type=_value,
        metavar="P",
        default="linux/amd64",
        help="target platform (default: %(default)s)",
    )


def _add_dry_run(parser: argparse.ArgumentParser) -> None:
    parser.add_argument(
        "--dry-run", action="store_true", help="print the commands without running them"
    )


def _parse(argv: Sequence[str]) -> argparse.Namespace:
    """Parse argv, letting image names and options come in any order.

    Everything after `--` is an image name. argparse alone takes only the first
    run of positionals, so later names are collected from the leftovers.
    """
    parser = build_parser()
    end = list(argv).index("--") if "--" in argv else len(argv)
    args, extras = parser.parse_known_args(argv[:end])
    rest = list(argv[end + 1 :])
    takes_images = hasattr(args, "images")
    unknown = [item for item in extras if not takes_images or item.startswith("-")]
    if not takes_images:
        unknown += rest
    if unknown:
        parser.error(f"unrecognized arguments: {' '.join(unknown)}")
    if takes_images:
        args.images += extras + rest
    return args


def main(
    argv: Sequence[str] | None = None,
    *,
    root: Path | None = None,
    env: Mapping[str, str] | None = None,
) -> int:
    args = _parse(sys.argv[1:] if argv is None else argv)
    try:
        _dispatch(
            args,
            root=repo_root() if root is None else root,
            env=os.environ if env is None else env,
        )
    except KeyboardInterrupt:
        return 130
    except CommandFailedError as error:
        print(f"error: {error}", file=sys.stderr)
        # A negative code means a signal; report it the way a shell does.
        return error.returncode if error.returncode > 0 else 128 - error.returncode
    except (CoderImagesError, OSError, UnicodeError) as error:
        print(f"error: {error}", file=sys.stderr)
        return 1
    return 0


def _dispatch(args: argparse.Namespace, *, root: Path, env: Mapping[str, str]) -> None:
    if args.command == "version":
        print(read_version(root))
        return

    runner = CommandRunner(dry_run=args.dry_run)
    if args.command == "release":
        release(root, runner=runner, version=args.version)
        return

    version = args.version or str(read_version(root))
    if args.command == "build":
        build_images(
            root,
            images=args.images,
            version=version,
            runner=runner,
            platform=args.platform,
            pull=args.pull,
            no_cache=args.no_cache,
        )
    else:
        publish_images(
            root,
            images=args.images,
            version=version,
            env=env,
            runner=runner,
            platform=args.platform,
            kind=args.kind,
            repo=args.repo,
        )
