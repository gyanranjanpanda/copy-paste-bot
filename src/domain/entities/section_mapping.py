from __future__ import annotations

from dataclasses import dataclass, field

from src.domain.entities.pdf_template import TemplateSection
from src.domain.entities.source_document import ContentSection


@dataclass(frozen=True)
class SectionMapping:
    """A matched pair linking source content to a PDF template section.

    confidence ranges from 0.0 (no match) to 1.0 (exact match).
    """

    source_section: ContentSection
    template_section: TemplateSection
    confidence: float
    injected_content: str = ""

    @property
    def is_high_confidence(self) -> bool:
        return self.confidence >= 0.8

    @property
    def needs_summarization(self) -> bool:
        return len(self.injected_content or self.source_section.content) > self.template_section.max_chars

    def with_injected_content(self, content: str) -> SectionMapping:
        """Return a new mapping with the specified injected content."""
        return SectionMapping(
            source_section=self.source_section,
            template_section=self.template_section,
            confidence=self.confidence,
            injected_content=content,
        )


@dataclass(frozen=True)
class UnmappedSection:
    """A source section that could not be matched to any template section."""

    section: ContentSection
    reason: str
    best_candidate: str | None = None
    best_score: float = 0.0


@dataclass
class InjectionResult:
    """Outcome of a complete fill operation.

    Accumulates both successful mappings and failures for reporting.
    """

    output_pdf_bytes: bytes
    mapped_sections: list[SectionMapping] = field(default_factory=list)
    unmapped_sections: list[UnmappedSection] = field(default_factory=list)
    warnings: list[str] = field(default_factory=list)

    @property
    def success_rate(self) -> float:
        total = len(self.mapped_sections) + len(self.unmapped_sections)
        if total == 0:
            return 0.0
        return len(self.mapped_sections) / total

    @property
    def has_warnings(self) -> bool:
        return len(self.warnings) > 0

    def add_warning(self, warning: str) -> None:
        self.warnings.append(warning)

    def summary(self) -> str:
        lines = [
            f"Mapped: {len(self.mapped_sections)} sections",
            f"Unmapped: {len(self.unmapped_sections)} sections",
            f"Success rate: {self.success_rate:.0%}",
        ]
        if self.warnings:
            lines.append(f"Warnings: {len(self.warnings)}")
        return "\n".join(lines)
