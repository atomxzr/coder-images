"""Errors the CLI reports as `error: <message>`."""

import shlex
from collections.abc import Sequence


class CoderImagesError(Exception):
    """Base class for expected failures."""


class CommandFailedError(CoderImagesError):
    """An external command exited with a nonzero status."""

    def __init__(self, command: Sequence[str], returncode: int) -> None:
        super().__init__(f"command failed with exit code {returncode}: {shlex.join(command)}")
        self.command = command
        self.returncode = returncode
