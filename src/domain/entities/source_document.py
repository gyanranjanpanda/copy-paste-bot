from __future__ import annotations

from dataclasses import dataclass, field
from datetime import date
from enum import Enum


class SectionType(Enum):
    """Classification of content section types found in source documents."""

    HEADING = "heading"
    SUBHEADING = "subheading"
    PARAGRAPH = "paragraph"
    BULLET_LIST = "bullet_list"
    NUMBERED_LIST = "numbered_list"
    DATE_ENTRY = "date_entry"
    TABLE = "table"


@dataclass(frozen=True)
class ContentSection:
    """A single extracted section from a source document.

    Immutable value object — identity is based on content, not reference.
    """

    name: str
    content: str
    section_type: SectionType
    order: int
    date: date | None = None
    subsections: list[ContentSection] = field(default_factory=list)

    @property
    def char_count(self) -> int:
        return len(self.content)

    @property
    def is_date_entry(self) -> bool:
        return self.date is not None or self.section_type == SectionType.DATE_ENTRY


@dataclass(frozen=True)
class SourceDocument:
    """Complete parsed representation of a source document.

    Contains all extracted sections in their original order.
    """

    file_name: str
    sections: list[ContentSection]
    raw_text: str = ""

    @property
    def section_count(self) -> int:
        return len(self.sections)

    @property
    def has_date_entries(self) -> bool:
        return any(section.is_date_entry for section in self.sections)

    def sections_by_type(self, section_type: SectionType) -> list[ContentSection]:
        return [s for s in self.sections if s.section_type == section_type]

    def sections_sorted_by_date(self) -> list[ContentSection]:
        """Return date-bearing sections in chronological order."""
        dated = [s for s in self.sections if s.date is not None]
        return sorted(dated, key=lambda s: s.date)  # type: ignore[arg-type]
