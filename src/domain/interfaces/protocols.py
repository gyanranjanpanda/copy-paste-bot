from __future__ import annotations

from pathlib import Path
from typing import Protocol

from src.domain.entities.pdf_template import PdfTemplate
from src.domain.entities.section_mapping import SectionMapping
from src.domain.entities.source_document import SourceDocument


class ContentExtractor(Protocol):
    """Contract for parsing source documents into structured sections.

    Each file format (DOCX, plain text, Google Docs) provides its own implementation.
    """

    def extract(self, source_path: Path) -> SourceDocument: ...

    def supports_format(self, file_extension: str) -> bool: ...


class TemplateAnalyzer(Protocol):
    """Contract for analyzing PDF templates to identify fillable sections.

    Implementations detect section headers, measure bounding boxes,
    and estimate character capacity for each region.
    """

    def analyze(self, pdf_path: Path) -> PdfTemplate: ...


class SectionMatcher(Protocol):
    """Contract for mapping source sections to PDF template sections.

    Implementations may use semantic similarity, fuzzy matching,
    or exact name matching to produce ranked mappings.
    """

    def match(
        self,
        source: SourceDocument,
        template: PdfTemplate,
    ) -> list[SectionMapping]: ...


class ContentInjector(Protocol):
    """Contract for writing matched content into a PDF template.

    Implementations overlay text onto the original PDF, preserving
    the template layout and only filling identified sections.
    """

    def inject(
        self,
        pdf_path: Path,
        template: PdfTemplate,
        mappings: list[SectionMapping],
    ) -> bytes: ...


class ContentSummarizer(Protocol):
    """Contract for shortening long content to fit section capacity.

    Implementations should preserve key facts, dates, and
    maintain a professional tone suitable for placement documents.
    """

    def summarize(self, text: str, max_chars: int) -> str: ...
