from __future__ import annotations

import logging
from pathlib import Path

from src.domain.entities.section_mapping import (
    InjectionResult,
    SectionMapping,
    UnmappedSection,
)
from src.domain.interfaces.protocols import (
    ContentExtractor,
    ContentInjector,
    ContentSummarizer,
    SectionMatcher,
    TemplateAnalyzer,
)

logger = logging.getLogger(__name__)


class FillPdfUseCase:
    """Orchestrates the complete document-to-PDF injection pipeline.

    Pipeline: extract source → analyze template → match sections → inject content → output PDF

    Handles:
    - Multiple source format via ContentExtractor implementations
    - Day-wise injection for chronological logs
    - Auto-summarization when content exceeds section capacity
    - Error accumulation without crashing on partial failures
    """

    def __init__(
        self,
        extractor: ContentExtractor,
        analyzer: TemplateAnalyzer,
        matcher: SectionMatcher,
        injector: ContentInjector,
        summarizer: ContentSummarizer,
    ) -> None:
        self._extractor = extractor
        self._analyzer = analyzer
        self._matcher = matcher
        self._injector = injector
        self._summarizer = summarizer

    def execute(
        self,
        source_path: Path,
        template_path: Path,
        enable_summarization: bool = True,
    ) -> InjectionResult:
        logger.info(
            "Starting PDF fill: source=%s, template=%s",
            source_path.name,
            template_path.name,
        )

        # Phase 1: Extract structured content from source
        source_document = self._extractor.extract(source_path)
        logger.info(
            "Extracted %d sections from source (%s)",
            source_document.section_count,
            source_path.name,
        )

        # Phase 2: Analyze PDF template structure
        pdf_template = self._analyzer.analyze(template_path)
        logger.info(
            "Found %d sections in template (%s)",
            pdf_template.section_count,
            template_path.name,
        )

        # Phase 3: Match source sections → template sections
        mappings = self._matcher.match(source_document, pdf_template)
        logger.info("Matched %d sections", len(mappings))

        # Phase 4: Auto-summarize oversized content
        if enable_summarization:
            mappings = self._apply_summarization(mappings)

        # Phase 5: Identify unmapped sections
        mapped_source_names = {m.source_section.name for m in mappings}
        unmapped: list[UnmappedSection] = []

        for section in source_document.sections:
            if section.name not in mapped_source_names:
                # Find the closest template section for diagnostic info
                best_candidate = None
                best_score = 0.0
                for tpl_section in pdf_template.sections:
                    from rapidfuzz import fuzz
                    score = fuzz.token_sort_ratio(
                        section.name.lower(),
                        tpl_section.name.lower(),
                    ) / 100.0
                    if score > best_score:
                        best_score = score
                        best_candidate = tpl_section.name

                unmapped.append(
                    UnmappedSection(
                        section=section,
                        reason=f"No template section matched above confidence threshold",
                        best_candidate=best_candidate,
                        best_score=best_score,
                    )
                )

        # Phase 6: Inject content into PDF
        output_bytes = self._injector.inject(template_path, pdf_template, mappings)

        injection_result = InjectionResult(
            output_pdf_bytes=output_bytes,
            mapped_sections=mappings,
            unmapped_sections=unmapped,
        )

        # Log unmapped sections as warnings
        for um in unmapped:
            warning = f"Unmapped: '{um.section.name}'"
            if um.best_candidate:
                warning += f" (closest: '{um.best_candidate}' at {um.best_score:.0%})"
            injection_result.add_warning(warning)
            logger.warning(warning)

        logger.info(
            "Fill complete: %s",
            injection_result.summary(),
        )

        return injection_result

    def _apply_summarization(
        self, mappings: list[SectionMapping]
    ) -> list[SectionMapping]:
        """Summarize content in mappings where it exceeds section capacity."""
        summarized_mappings: list[SectionMapping] = []

        for mapping in mappings:
            if mapping.needs_summarization:
                max_chars = mapping.template_section.max_chars
                original_content = mapping.injected_content or mapping.source_section.content

                logger.info(
                    "Summarizing content for '%s': %d chars → max %d chars",
                    mapping.template_section.name,
                    len(original_content),
                    max_chars,
                )

                summarized = self._summarizer.summarize(original_content, max_chars)
                mapping = mapping.with_injected_content(summarized)

            summarized_mappings.append(mapping)

        return summarized_mappings
