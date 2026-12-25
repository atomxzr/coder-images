"""Test doubles shared by the test modules."""

import subprocess
from collections.abc import Sequence

from coder_images.errors import CoderImagesError


class FakeRunner:
    """A Runner that records calls instead of launching processes.

    Queries without a configured result fail with exit code 1.
    """

    def __init__(self, *, dry_run: bool = False) -> None:
        self.dry_run = dry_run
        self.missing: set[str] = set()
        self.info_messages: list[str] = []
        self.required: list[str] = []
        self.run_calls: list[tuple[list[str], str | None]] = []
        self.query_calls: list[list[str]] = []
        self._queries: dict[tuple[str, ...], tuple[int, str, str]] = {}

    def set_query(
        self,
        args_sequence: Sequence[str],
        *,
        returncode: int = 0,
        stdout: str = "",
        stderr: str = "",
    ) -> None:
        self._queries[tuple(args_sequence)] = (returncode, stdout, stderr)

    def info(self, message: str) -> None:
        self.info_messages.append(message)

    def require(self, executable: str) -> None:
        self.required.append(executable)
        if executable in self.missing:
            raise CoderImagesError(f"missing command: {executable}")

    def run(self, args: Sequence[str], *, stdin: str | None = None) -> None:
        self.run_calls.append((list(args), stdin))

    def query(self, args: Sequence[str]) -> subprocess.CompletedProcess[str]:
        self.query_calls.append(list(args))
        returncode, stdout, stderr = self._queries.get(tuple(args), (1, "", ""))
        return subprocess.CompletedProcess(list(args), returncode, stdout, stderr)
