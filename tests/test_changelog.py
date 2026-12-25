from datetime import date

import pytest

from coder_images.changelog import promote_unreleased
from coder_images.errors import CoderImagesError

PREAMBLE = "# Changelog\n\nAll notable changes to this project are documented in this file.\n\n"
BODY = "### Added\n\n- A new thing."
OLDER = "## [2026.12.24] - 2026-12-24\n\n### Fixed\n\n- An old thing.\n"
CHANGELOG = f"{PREAMBLE}## [Unreleased]\n\n{BODY}\n\n{OLDER}"
PROMOTED = f"{PREAMBLE}## [Unreleased]\n\n## [2026.12.25] - 2026-12-25\n\n{BODY}\n\n{OLDER}"


def promote(text: str) -> tuple[str, str]:
    result = promote_unreleased(text, version="2026.12.25", release_date=date(2026, 12, 25))
    return result.text, result.notes


def failure(text: str) -> str:
    with pytest.raises(CoderImagesError) as error:
        promote(text)
    return str(error.value)


def test_promote_unreleased() -> None:
    assert promote(CHANGELOG) == (PROMOTED, BODY)


def test_promote_unreleased_without_older_sections() -> None:
    text, notes = promote(f"{PREAMBLE}## [Unreleased]\n{BODY}\n\n\n")

    assert text == f"{PREAMBLE}## [Unreleased]\n\n## [2026.12.25] - 2026-12-25\n\n{BODY}\n"
    assert notes == BODY


def test_promote_unreleased_keeps_crlf() -> None:
    text, notes = promote(CHANGELOG.replace("\n", "\r\n"))

    assert text == PROMOTED.replace("\n", "\r\n")
    assert notes == BODY


def test_promote_unreleased_missing_section() -> None:
    assert failure(f"{PREAMBLE}{OLDER}") == "CHANGELOG.md is missing the ## [Unreleased] section"


def test_promote_unreleased_duplicate_section() -> None:
    text = f"{CHANGELOG}\n## [Unreleased]\n\n- Again.\n"

    assert failure(text) == "CHANGELOG.md has more than one ## [Unreleased] section"


def test_promote_unreleased_without_bullets() -> None:
    text = f"{PREAMBLE}## [Unreleased]\n\n### Added\n\n{OLDER}"

    assert failure(text) == "CHANGELOG.md has no entries under ## [Unreleased]"
