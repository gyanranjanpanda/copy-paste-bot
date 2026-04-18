from __future__ import annotations

import logging
import re
from datetime import date, datetime
from pathlib import Path

from docx import Document as DocxDocument
from docx.enum.text import WD_ALIGN_PARAGRAPH

from src.domain.entities.source_document import (
    ContentSection,
    SectionType,
    SourceDocument,
)

logger = logging.getLogger(__name__)

# Matches dates like 01/05/2026, 2026-01-05, January 5 2026, 5 Jan 2026
_DATE_PATTERNS = [
    (r"\d{1,2}/\d{1,2}/\d{2,4}", "%d/%m/%Y"),
    (r"\d{4}-\d{2}-\d{2}", "%Y-%m-%d"),
    (r"\d{1,2}-\d{1,2}-\d{2,4}", "%d-%m-%Y"),
]

_MONTH_NAMES_PATTERN = re.compile(
    r"(?:January|February|March|April|May|June|July|August|September|October|November|December)"
    r"\s+\d{1,2},?\s+\d{4}",
    re.IGNORECASE,
)


def _try_parse_date(text: str) -> date | None:
    """Attempt to extract a date from text using multiple format patterns."""
    for pattern, fmt in _DATE_PATTERNS:
        match = re.search(pattern, text)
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


def _classify_paragraph_type(paragraph) -> SectionType:
    """Determine section type from DOCX paragraph style and content."""
    style_name = (paragraph.style.name or "").lower()

    if "heading 1" in style_name or "title" in style_name:
        return SectionType.HEADING
    if "heading" in style_name:
        return SectionType.SUBHEADING
    if "list" in style_name or "bullet" in style_name:
        return SectionType.BULLET_LIST
    if "number" in style_name:
        return SectionType.NUMBERED_LIST

    text = paragraph.text.strip()
    if text.startswith(("- ", "• ", "* ", "○ ")):
        return SectionType.BULLET_LIST
    if re.match(r"^\d+[\.\)]\s", text):
        return SectionType.NUMBERED_LIST

    return SectionType.PARAGRAPH


class DocxContentExtractor:
    """Extracts structured content from Microsoft Word (.docx) files.

    Groups paragraphs under their nearest heading to form logical sections.
    Detects dates, bullet lists, and numbered lists from both styles and content heuristics.
    """

    def extract(self, source_path: Path) -> SourceDocument:
        logger.info("Parsing DOCX: %s", source_path.name)
        doc = DocxDocument(str(source_path))

        sections: list[ContentSection] = []
        current_heading: str = "Untitled Section"
        current_content_lines: list[str] = []
        current_type = SectionType.PARAGRAPH
        current_date: date | None = None
        order_counter = 0

        raw_text_parts: list[str] = []

        for paragraph in doc.paragraphs:
            text = paragraph.text.strip()
            if not text:
                continue

            raw_text_parts.append(text)
            para_type = _classify_paragraph_type(paragraph)
            detected_date = _try_parse_date(text)

            # New heading → flush previous section
            if para_type in (SectionType.HEADING, SectionType.SUBHEADING):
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

                current_heading = text
                current_content_lines = []
                current_type = SectionType.PARAGRAPH
                current_date = detected_date
                continue

            # Date entry detected — might signal a new day-wise section
            if detected_date and not current_date:
                current_date = detected_date
                current_type = SectionType.DATE_ENTRY

            if para_type in (SectionType.BULLET_LIST, SectionType.NUMBERED_LIST):
                current_type = para_type

            current_content_lines.append(text)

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
            raw_text="\n\n".join(raw_text_parts),
        )

    def supports_format(self, file_extension: str) -> bool:
        return file_extension.lower() in (".docx", ".doc")
