"""Promote the Unreleased section of CHANGELOG.md to a dated release."""

from dataclasses import dataclass
from datetime import date

from coder_images.errors import CoderImagesError

_UNRELEASED = "## [Unreleased]"


@dataclass(frozen=True)
class PromotedChangelog:
    text: str
    notes: str


def promote_unreleased(text: str, *, version: str, release_date: date) -> PromotedChangelog:
    """Keep the document's line endings; the returned notes always use LF."""
    newline = "\r\n" if "\r\n" in text else "\n"
    lines = text.replace("\r\n", "\n").split("\n")

    headings = [index for index, line in enumerate(lines) if line.rstrip() == _UNRELEASED]
    if not headings:
        raise CoderImagesError(f"CHANGELOG.md is missing the {_UNRELEASED} section")
    if len(headings) > 1:
        raise CoderImagesError(f"CHANGELOG.md has more than one {_UNRELEASED} section")

    start = headings[0]
    end = next(
        (index for index in range(start + 1, len(lines)) if lines[index].startswith("## ")),
        len(lines),
    )
    body = lines[start + 1 : end]
    if not any(line.lstrip().startswith("- ") for line in body):
        raise CoderImagesError(f"CHANGELOG.md has no entries under {_UNRELEASED}")
    notes = "\n".join(body).strip()

    promoted = [
        *lines[:start],
        _UNRELEASED,
        "",
        f"## [{version}] - {release_date.isoformat()}",
        "",
        *notes.split("\n"),
        "",
        # Older sections follow unchanged; without any, this ends the file with one newline.
        *lines[end:],
    ]
    return PromotedChangelog(text=newline.join(promoted), notes=notes)
