"""The single place that launches external commands."""

import shlex
import shutil
import subprocess
import sys
from collections.abc import Sequence
from typing import Protocol, TextIO

from coder_images.errors import CoderImagesError, CommandFailedError


class Runner(Protocol):
    dry_run: bool

    def info(self, message: str) -> None: ...

    def require(self, executable: str) -> None: ...

    def run(self, args: Sequence[str], *, stdin: str | None = None) -> None: ...

    def query(self, args: Sequence[str]) -> subprocess.CompletedProcess[str]: ...


class CommandRunner:
    """Run commands without a shell, logging to stderr."""

    def __init__(self, *, dry_run: bool = False, stderr: TextIO | None = None) -> None:
        self.dry_run = dry_run
        self._stderr = stderr or sys.stderr

    def info(self, message: str) -> None:
        print(message, file=self._stderr, flush=True)

    def require(self, executable: str) -> None:
        if shutil.which(executable) is None:
            raise CoderImagesError(f"missing command: {executable}")

    def run(self, args: Sequence[str], *, stdin: str | None = None) -> None:
        """Run a command, or only print it in dry-run. stdin is never printed."""
        if self.dry_run:
            self.info(f"+ {shlex.join(args)}")
            return
        try:
            result = subprocess.run(list(args), input=stdin, text=True, check=False)
        except FileNotFoundError:
            raise CoderImagesError(f"missing command: {args[0]}") from None
        if result.returncode != 0:
            raise CommandFailedError(args, result.returncode)

    def query(self, args: Sequence[str]) -> subprocess.CompletedProcess[str]:
        """Run a read-only lookup, even in dry-run, and capture its output."""
        try:
            return subprocess.run(
                list(args),
                capture_output=True,
                text=True,
                encoding="utf-8",
                errors="replace",
                check=False,
            )
        except FileNotFoundError:
            raise CoderImagesError(f"missing command: {args[0]}") from None
