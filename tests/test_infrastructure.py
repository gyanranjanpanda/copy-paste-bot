from __future__ import annotations

import pytest
from pathlib import Path

from src.infrastructure.parsers.plain_text_parser import PlainTextContentExtractor
from src.infrastructure.summarizer.text_summarizer import ExtractiveSummarizer
from src.domain.entities.source_document import SectionType


@pytest.fixture
def sample_text_file(tmp_path: Path) -> Path:
    content = """WORK EXPERIENCE
Worked at Acme Corp as a software engineer.
Built microservices using Python and FastAPI.
- Designed REST APIs
- Implemented CI/CD pipelines
- Mentored junior developers

EDUCATION
B.Tech in Computer Science from IIT Delhi, 2024.
CGPA: 9.2/10

SKILLS
- Python, Rust, JavaScript
- Docker, Kubernetes
- PostgreSQL, Redis
"""
    file_path = tmp_path / "resume_content.txt"
    file_path.write_text(content)
    return file_path


class TestPlainTextParser:
    def test_extracts_sections_from_caps_headings(self, sample_text_file: Path):
        extractor = PlainTextContentExtractor()
        doc = extractor.extract(sample_text_file)

        assert doc.section_count >= 3
        section_names = [s.name for s in doc.sections]
        assert "WORK EXPERIENCE" in section_names
        assert "EDUCATION" in section_names
        assert "SKILLS" in section_names

    def test_detects_bullet_lists(self, sample_text_file: Path):
        extractor = PlainTextContentExtractor()
        doc = extractor.extract(sample_text_file)

        bullet_sections = doc.sections_by_type(SectionType.BULLET_LIST)
        assert len(bullet_sections) >= 1

    def test_supports_txt_extension(self):
        extractor = PlainTextContentExtractor()
        assert extractor.supports_format(".txt") is True
        assert extractor.supports_format(".pdf") is False


class TestExtractiveSummarizer:
    def test_returns_original_when_under_limit(self):
        summarizer = ExtractiveSummarizer()
        short_text = "This is a short sentence."
        assert summarizer.summarize(short_text, max_chars=100) == short_text

    def test_summarizes_long_text(self):
        summarizer = ExtractiveSummarizer(max_sentences=2)
        long_text = (
            "The project involved building a real-time data pipeline. "
            "We used Apache Kafka for message streaming. "
            "The pipeline processed over 10 million events per day. "
            "Performance was optimized using batch processing techniques. "
            "The system achieved 99.9% uptime during the evaluation period."
        )
        summary = summarizer.summarize(long_text, max_chars=150)
        assert len(summary) <= 150
        assert summary.endswith(".")

    def test_handles_single_long_sentence(self):
        summarizer = ExtractiveSummarizer()
        single = "A " * 500
        result = summarizer.summarize(single.strip(), max_chars=50)
        assert len(result) <= 50
        assert result.endswith("...")
