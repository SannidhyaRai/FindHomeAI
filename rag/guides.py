"""Loads Guide's documents and splits them into sections."""

import re
from datetime import date
from pathlib import Path
from typing import NamedTuple

from pydantic import BaseModel, ConfigDict, Field

from config.settings import GUIDES_DIR

_SOURCE_LINK = re.compile(r"\[([^\]]+)\]\((https://[^\s)]+)\)")


class Source(NamedTuple):
    name: str
    url: str


class GuideSection(BaseModel):
    """One section of a guide. This is what document search returns."""

    model_config = ConfigDict(frozen=True)

    id: str
    guide: str
    heading: str
    text: str = Field(min_length=1)
    region: str
    checked: date  # When the facts were last checked against the sources
    sources: tuple[Source, ...] = Field(min_length=1)


def _slug(text: str) -> str:
    return re.sub(r"[^a-z0-9]+", "-", text.lower()).strip("-")


def parse_guide(name: str, content: str) -> list[GuideSection]:
    """Split a guide at its "##" headings. Every section must name its sources."""
    _, header, body = content.split("---\n", 2)
    details = dict(line.split(": ", 1) for line in header.strip().splitlines())

    sections = []
    for block in re.split(r"^## ", body, flags=re.MULTILINE)[1:]:
        heading, rest = block.split("\n", 1)
        text, marker, source_line = rest.rpartition("\nSources: ")
        if not marker:
            raise ValueError(f"{name}: section '{heading}' has no sources")
        sections.append(
            GuideSection(
                id=f"{name}/{_slug(heading)}",
                guide=details["title"],
                heading=heading.strip(),
                text=text.strip(),
                region=details["region"],
                checked=details["checked"],
                sources=tuple(Source(*link) for link in _SOURCE_LINK.findall(source_line)),
            )
        )
    return sections


def load_guides(folder: Path = GUIDES_DIR) -> list[GuideSection]:
    return [
        section
        for path in sorted(folder.glob("*.md"))
        for section in parse_guide(path.stem, path.read_text(encoding="utf-8"))
    ]
