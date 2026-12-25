from datetime import date
from pathlib import Path

import pytest

from coder_images.calver import CalVer, next_version, parse_calver, read_version
from coder_images.errors import CoderImagesError

TODAY = date(2026, 12, 25)


def invalid(value: str) -> str:
    return f"invalid version '{value}' (expected YYYY.MM.DD or YYYY.MM.DD.N)"


def test_parse_calver() -> None:
    version = parse_calver("2026.12.25")

    assert version == CalVer(2026, 12, 25)
    assert str(version) == "2026.12.25"
    assert version.month_tag == "2026.12"
    assert version.heading_date == "2026-12-25"
    assert version.release_date == TODAY

    serial = parse_calver("2026.12.25.1")

    assert serial == CalVer(2026, 12, 25, 1)
    assert str(serial) == "2026.12.25.1"
    assert version < serial


@pytest.mark.parametrize(
    "value",
    [
        "2026.02.30",
        "2026.1.1",
        "2026.12.25.0",
        "nope",
        "2026.12.25.01",
        "2026.12.25\n",
        "\u0662\u0660\u0662\u0666.12.25",
        "2026.12.25." + "9" * 5000,
    ],
)
def test_parse_calver_rejects_bad_values(value: str) -> None:
    with pytest.raises(CoderImagesError) as error:
        parse_calver(value)

    assert str(error.value) == invalid(value)


@pytest.mark.parametrize("content", [b"2026.12.25\n", b"2026.12.25\r\n"])
def test_read_version(tmp_path: Path, content: bytes) -> None:
    (tmp_path / "VERSION").write_bytes(content)

    assert read_version(tmp_path) == CalVer(2026, 12, 25)


def test_read_version_missing_file(tmp_path: Path) -> None:
    with pytest.raises(CoderImagesError) as error:
        read_version(tmp_path)

    assert str(error.value) == f"missing VERSION file: {tmp_path / 'VERSION'}"


def test_read_version_not_utf8(tmp_path: Path) -> None:
    (tmp_path / "VERSION").write_bytes(b"\xff\xfe2\x000\x00")

    with pytest.raises(CoderImagesError) as error:
        read_version(tmp_path)

    assert str(error.value).startswith(f"cannot read VERSION file: {tmp_path / 'VERSION'}")


def test_read_version_unreadable(tmp_path: Path) -> None:
    (tmp_path / "VERSION").mkdir()

    with pytest.raises(CoderImagesError) as error:
        read_version(tmp_path)

    assert str(error.value).startswith(f"cannot read VERSION file: {tmp_path / 'VERSION'}")


def test_next_version_first_of_day() -> None:
    assert next_version(TODAY, []) == CalVer(2026, 12, 25)


def test_next_version_same_day() -> None:
    tags = {"v2026.12.24", "v2026.12.25", "v2026.12.25.1"}

    assert str(next_version(TODAY, tags)) == "2026.12.25.2"
    assert str(next_version(TODAY, ["v2026.12.25"])) == "2026.12.25.1"


def test_next_version_ignores_malformed_and_other_tags() -> None:
    tags = [
        "v2026.12.25",
        "v2026.12.24.7",
        "v2026.12.25.0",
        "v2026.12.25.09",
        "v2026.12.25.x",
        "v2026.12.25-rc1",
        "2026.12.25.5",
        "v2026.02.30",
        "nope",
    ]

    assert str(next_version(TODAY, tags)) == "2026.12.25.1"
