"""CalVer versions look like YYYY.MM.DD, or YYYY.MM.DD.N for later releases that day."""

import re
from collections.abc import Iterable
from dataclasses import dataclass
from datetime import date
from pathlib import Path

from coder_images.errors import CoderImagesError

_CALVER = re.compile(r"([0-9]{4})\.([0-9]{2})\.([0-9]{2})(?:\.([1-9][0-9]*))?")


@dataclass(frozen=True, order=True)
class CalVer:
    year: int
    month: int
    day: int
    serial: int = 0

    def __str__(self) -> str:
        base = f"{self.month_tag}.{self.day:02d}"
        return f"{base}.{self.serial}" if self.serial else base

    @property
    def month_tag(self) -> str:
        return f"{self.year:04d}.{self.month:02d}"

    @property
    def heading_date(self) -> str:
        return self.release_date.isoformat()

    @property
    def release_date(self) -> date:
        return date(self.year, self.month, self.day)


def parse_calver(value: str) -> CalVer:
    error = CoderImagesError(f"invalid version '{value}' (expected YYYY.MM.DD or YYYY.MM.DD.N)")
    match = _CALVER.fullmatch(value)
    if not match:
        raise error
    try:
        year, month, day, serial = (int(part) for part in match.groups(default="0"))
        date(year, month, day)
    except ValueError:
        raise error from None
    return CalVer(year, month, day, serial)


def read_version(root: Path) -> CalVer:
    path = root / "VERSION"
    try:
        content = path.read_text(encoding="utf-8")
    except FileNotFoundError:
        raise CoderImagesError(f"missing VERSION file: {path}") from None
    except (OSError, UnicodeDecodeError) as error:
        raise CoderImagesError(f"cannot read VERSION file: {path}: {error}") from None
    return parse_calver(content.strip())


def next_version(today: date, tags: Iterable[str]) -> CalVer:
    """Return today's first version not already used by a vVERSION tag."""
    serials: list[int] = []
    for tag in tags:
        if not tag.startswith("v"):
            continue
        try:
            version = parse_calver(tag.removeprefix("v"))
        except CoderImagesError:
            continue
        if version.release_date == today:
            serials.append(version.serial)
    serial = max(serials) + 1 if serials else 0
    return CalVer(today.year, today.month, today.day, serial)
