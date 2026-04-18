from __future__ import annotations

import logging
import re
from datetime import date, datetime
from pathlib import Path

from src.domain.entities.source_document import (
    ContentSection,
    SectionType,
    SourceDocument,
)

logger = logging.getLogger(__name__)

_DATE_PATTERNS = [
    (re.compile(r"\d{1,2}/\d{1,2}/\d{2,4}"), "%d/%m/%Y"),
    (re.compile(r"\d{4}-\d{2}-\d{2}"), "%Y-%m-%d"),
    (re.compile(r"\d{1,2}-\d{1,2}-\d{2,4}"), "%d-%m-%Y"),
]

_MONTH_NAMES_PATTERN = re.compile(
    r"(?:January|February|March|April|May|June|July|August|September|October|November|December)"
    r"\s+\d{1,2},?\s+\d{4}",
    re.IGNORECASE,
)

# Heuristic: ALL-CAPS line with ≥ 3 chars and no sentence-ending punctuation
_HEADING_PATTERN = re.compile(r"^[A-Z][A-Z\s\d:&-]{2,}$")

# Underline-style heading: text followed by a line of === or ---
_UNDERLINE_HEADING = re.compile(r"^[=\-]{3,}$")

_BULLET_PREFIXES = ("- ", "• ", "* ", "○ ", "– ", "→ ")


def _try_parse_date(text: str) -> date | None:
    for pattern, fmt in _DATE_PATTERNS:
        match = pattern.search(text)
        if match:
            try:
                return datetime.strptime(match.group(), fmt).date()
            except ValueError:
                continue

    month_match = _MONTH_NAMES_PATTERN.search(text)
    if month_match:
        cleaned = month_match.group().replace(",", "")
        try:
            return datetime.strptime(cleaned, "%B %d %Y").date()
        except ValueError:
            pass
    return None


def _is_heading_line(line: str) -> bool:
    """Detect headings: ALL CAPS lines, or lines ending with a colon."""
    stripped = line.strip()
    if not stripped:
        return False
    if _HEADING_PATTERN.match(stripped):
        return True
    # "Section Name:" pattern (title-case ending with colon)
    if stripped.endswith(":") and len(stripped) < 60 and stripped[0].isupper():
        return True
    return False


def _classify_line(line: str) -> SectionType:
    stripped = line.strip()
    if any(stripped.startswith(prefix) for prefix in _BULLET_PREFIXES):
        return SectionType.BULLET_LIST
    if re.match(r"^\d+[\.\)]\s", stripped):
        return SectionType.NUMBERED_LIST
    return SectionType.PARAGRAPH


class PlainTextContentExtractor:
    """Extracts structured content from plain text files using heuristics.

    Detects:
    - Headings: ALL CAPS lines, "Title:" lines, underlined lines (===, ---)
    - Bullets: lines starting with -, •, *, ○
    - Numbered lists: lines starting with 1. or 1)
    - Dates: common date formats in any line
    """

    def extract(self, source_path: Path) -> SourceDocument:
        logger.info("Parsing plain text: %s", source_path.name)
        raw_text = source_path.read_text(encoding="utf-8")
        lines = raw_text.splitlines()

        sections: list[ContentSection] = []
        current_heading = "Untitled Section"
        current_content_lines: list[str] = []
        current_type = SectionType.PARAGRAPH
        current_date: date | None = None
        order_counter = 0

        for i, line in enumerate(lines):
            stripped = line.strip()

            # Skip blank lines (but they help delimit sections)
            if not stripped:
                continue

            # Check if next line is an underline (=== or ---), making this line a heading
            is_underlined_heading = (
                i + 1 < len(lines) and _UNDERLINE_HEADING.match(lines[i + 1].strip())
            )

            detected_date = _try_parse_date(stripped)

            if _is_heading_line(stripped) or is_underlined_heading:
                # Flush previous section
                if current_content_lines:
                    sections.append(
                        ContentSection(
                            name=current_heading,
                            content="\n".join(current_content_lines),
                            section_type=current_type,
                            order=order_counter,
                            date=current_date,
                        )
                    )
                    order_counter += 1

                current_heading = stripped.rstrip(":")
                current_content_lines = []
                current_type = SectionType.PARAGRAPH
                current_date = detected_date
                continue

            # Skip underline markers themselves
            if _UNDERLINE_HEADING.match(stripped):
                continue

            if detected_date and not current_date:
                current_date = detected_date
                current_type = SectionType.DATE_ENTRY

            line_type = _classify_line(stripped)
            if line_type in (SectionType.BULLET_LIST, SectionType.NUMBERED_LIST):
                current_type = line_type

            current_content_lines.append(stripped)

        # Flush final section
        if current_content_lines:
            sections.append(
                ContentSection(
                    name=current_heading,
                    content="\n".join(current_content_lines),
                    section_type=current_type,
                    order=order_counter,
                    date=current_date,
                )
            )

        logger.info("Extracted %d sections from %s", len(sections), source_path.name)

        return SourceDocument(
            file_name=source_path.name,
            sections=sections,
            raw_text=raw_text,
        )

    def supports_format(self, file_extension: str) -> bool:
        return file_extension.lower() in (".txt", ".text", ".md")
