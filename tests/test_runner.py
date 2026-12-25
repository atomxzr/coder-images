import io
import subprocess
import sys
from typing import NoReturn

import pytest

from coder_images.errors import CoderImagesError, CommandFailedError
from coder_images.runner import CommandRunner

MISSING = "definitely-not-a-real-binary"


def test_dry_run_prints_and_does_not_execute(monkeypatch: pytest.MonkeyPatch) -> None:
    def forbidden(*args: object, **kwargs: object) -> NoReturn:
        raise AssertionError("dry-run must not launch a process")

    monkeypatch.setattr(subprocess, "run", forbidden)
    stderr = io.StringIO()

    CommandRunner(dry_run=True, stderr=stderr).run(["docker", "build", "hello world"])

    assert stderr.getvalue() == "+ docker build 'hello world'\n"


def test_dry_run_does_not_print_stdin() -> None:
    stderr = io.StringIO()

    CommandRunner(dry_run=True, stderr=stderr).run(["docker", "login"], stdin="s3cret")

    assert "s3cret" not in stderr.getvalue()


def test_info_writes_a_line_to_stderr(capsys: pytest.CaptureFixture[str]) -> None:
    CommandRunner().info("hello")

    assert capsys.readouterr() == ("", "hello\n")


def test_run_passes_stdin() -> None:
    script = "import sys; sys.exit(0 if sys.stdin.read() == 'token' else 1)"

    CommandRunner(stderr=io.StringIO()).run([sys.executable, "-c", script], stdin="token")


def test_run_raises_with_exit_code() -> None:
    runner = CommandRunner(stderr=io.StringIO())

    with pytest.raises(CommandFailedError) as caught:
        runner.run([sys.executable, "-c", "import sys; sys.exit(3)"])

    assert caught.value.returncode == 3


def test_run_missing_executable() -> None:
    with pytest.raises(CoderImagesError, match=f"^missing command: {MISSING}$"):
        CommandRunner(stderr=io.StringIO()).run([MISSING])


def test_require_missing_executable() -> None:
    with pytest.raises(CoderImagesError, match=f"^missing command: {MISSING}$"):
        CommandRunner().require(MISSING)


def test_query_captures_stdout() -> None:
    result = CommandRunner(dry_run=True).query([sys.executable, "-c", "print('ok')"])

    assert result.returncode == 0
    assert result.stdout == "ok\n"


def test_query_returns_nonzero_without_raising() -> None:
    result = CommandRunner().query([sys.executable, "-c", "import sys; sys.exit(3)"])

    assert result.returncode == 3


def test_query_missing_executable() -> None:
    with pytest.raises(CoderImagesError, match=f"^missing command: {MISSING}$"):
        CommandRunner().query([MISSING])
