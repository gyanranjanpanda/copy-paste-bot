from __future__ import annotations

import pytest
from datetime import date

from src.domain.entities.source_document import ContentSection, SectionType, SourceDocument
from src.domain.entities.pdf_template import BoundingBox, TemplateSection, PdfTemplate
from src.domain.entities.section_mapping import SectionMapping, UnmappedSection, InjectionResult


class TestContentSection:
    def test_char_count_returns_content_length(self):
        section = ContentSection(name="Intro", content="Hello world", section_type=SectionType.PARAGRAPH, order=0)
        assert section.char_count == 11

    def test_is_date_entry_with_date(self):
        section = ContentSection(name="Day 1", content="Work done", section_type=SectionType.DATE_ENTRY, order=0, date=date(2026, 1, 15))
        assert section.is_date_entry is True

    def test_is_date_entry_without_date(self):
        section = ContentSection(name="Intro", content="No date", section_type=SectionType.PARAGRAPH, order=0)
        assert section.is_date_entry is False

    def test_frozen_immutability(self):
        section = ContentSection(name="X", content="Y", section_type=SectionType.HEADING, order=0)
        with pytest.raises(AttributeError):
            section.name = "Z"


class TestSourceDocument:
    def test_section_count(self):
        sections = [
            ContentSection(name="A", content="a", section_type=SectionType.HEADING, order=0),
            ContentSection(name="B", content="b", section_type=SectionType.PARAGRAPH, order=1),
        ]
        doc = SourceDocument(file_name="test.docx", sections=sections)
        assert doc.section_count == 2

    def test_has_date_entries_true(self):
        sections = [ContentSection(name="Day 1", content="x", section_type=SectionType.DATE_ENTRY, order=0, date=date(2026, 3, 1))]
        doc = SourceDocument(file_name="log.txt", sections=sections)
        assert doc.has_date_entries is True

    def test_sections_sorted_by_date(self):
        s1 = ContentSection(name="Day 2", content="b", section_type=SectionType.DATE_ENTRY, order=1, date=date(2026, 3, 2))
        s2 = ContentSection(name="Day 1", content="a", section_type=SectionType.DATE_ENTRY, order=0, date=date(2026, 3, 1))
        doc = SourceDocument(file_name="log.txt", sections=[s1, s2])
        sorted_sections = doc.sections_sorted_by_date()
        assert sorted_sections[0].name == "Day 1"
        assert sorted_sections[1].name == "Day 2"


class TestBoundingBox:
    def test_width_and_height(self):
        bbox = BoundingBox(x0=10, y0=20, x1=110, y1=120)
        assert bbox.width == 100
        assert bbox.height == 100
        assert bbox.area == 10000


class TestTemplateSection:
    def test_capacity_small(self):
        section = TemplateSection(name="Title", bbox=BoundingBox(0, 0, 100, 20), page_number=1, max_chars=50)
        assert section.capacity_description == "small"

    def test_capacity_large(self):
        section = TemplateSection(name="Body", bbox=BoundingBox(0, 0, 500, 400), page_number=1, max_chars=1000)
        assert section.capacity_description == "large"


class TestPdfTemplate:
    def test_find_section_by_name_case_insensitive(self):
        section = TemplateSection(name="Work Experience", bbox=BoundingBox(0, 0, 100, 100), page_number=1, max_chars=500)
        template = PdfTemplate(file_name="t.pdf", sections=[section], page_count=1)
        found = template.find_section_by_name("work experience")
        assert found is not None
        assert found.name == "Work Experience"

    def test_find_section_returns_none_for_missing(self):
        template = PdfTemplate(file_name="t.pdf", sections=[], page_count=1)
        assert template.find_section_by_name("nonexistent") is None


class TestSectionMapping:
    def test_needs_summarization_when_oversized(self):
        source = ContentSection(name="A", content="x" * 1000, section_type=SectionType.PARAGRAPH, order=0)
        target = TemplateSection(name="A", bbox=BoundingBox(0, 0, 100, 50), page_number=1, max_chars=100)
        mapping = SectionMapping(source_section=source, template_section=target, confidence=0.9)
        assert mapping.needs_summarization is True

    def test_with_injected_content_returns_new_mapping(self):
        source = ContentSection(name="A", content="original", section_type=SectionType.PARAGRAPH, order=0)
        target = TemplateSection(name="A", bbox=BoundingBox(0, 0, 100, 50), page_number=1, max_chars=500)
        mapping = SectionMapping(source_section=source, template_section=target, confidence=0.85)
        updated = mapping.with_injected_content("summarized")
        assert updated.injected_content == "summarized"
        assert mapping.injected_content == ""  # Original unchanged


class TestInjectionResult:
    def test_success_rate_calculation(self):
        source = ContentSection(name="A", content="x", section_type=SectionType.PARAGRAPH, order=0)
        target = TemplateSection(name="A", bbox=BoundingBox(0, 0, 100, 50), page_number=1, max_chars=500)
        mapped = [SectionMapping(source_section=source, template_section=target, confidence=0.9)]
        unmapped = [UnmappedSection(section=source, reason="no match")]

        result = InjectionResult(output_pdf_bytes=b"", mapped_sections=mapped, unmapped_sections=unmapped)
        assert result.success_rate == 0.5

    def test_summary_format(self):
        result = InjectionResult(output_pdf_bytes=b"", mapped_sections=[], unmapped_sections=[])
        summary = result.summary()
        assert "Mapped: 0" in summary
