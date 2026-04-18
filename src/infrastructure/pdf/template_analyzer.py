from __future__ import annotations

import logging
from pathlib import Path

import pdfplumber

from src.domain.entities.pdf_template import (
    BoundingBox,
    PdfTemplate,
    TemplateSection,
)

logger = logging.getLogger(__name__)

# Font size threshold to distinguish section headers from body text
_HEADER_FONT_SIZE_RATIO = 1.2  # 20% larger than median = likely a header

# Minimum vertical gap (points) between sections to treat as separate regions
_MIN_SECTION_GAP = 15.0

# Characters-per-point estimate: avg chars that fit in one point of width
# at a given font size (empirical for Helvetica-like fonts)
_CHARS_PER_POINT_AT_10PT = 0.18


def _estimate_max_chars(bbox: BoundingBox, font_size: float, line_spacing: float = 1.3) -> int:
    """Estimate how many characters fit in a bounding box region.

    Uses the box dimensions and font metrics to compute capacity.
    """
    chars_per_line = int(bbox.width * _CHARS_PER_POINT_AT_10PT * (10.0 / font_size))
    line_height = font_size * line_spacing
    num_lines = max(1, int(bbox.height / line_height))
    return chars_per_line * num_lines


class PdfPlumberTemplateAnalyzer:
    """Analyzes PDF templates to identify fillable sections using pdfplumber.

    Strategy:
    1. Extract all text elements with their positions and font sizes
    2. Identify section headers by detecting font size jumps (larger = header)
    3. Compute bounding boxes for the content region below each header
    4. Estimate character capacity for each region
    """

    def analyze(self, pdf_path: Path) -> PdfTemplate:
        logger.info("Analyzing PDF template: %s", pdf_path.name)

        with pdfplumber.open(str(pdf_path)) as pdf:
            page_count = len(pdf.pages)
            page_width = pdf.pages[0].width if pdf.pages else 612.0
            page_height = pdf.pages[0].height if pdf.pages else 792.0

            all_sections: list[TemplateSection] = []

            for page_num, page in enumerate(pdf.pages, start=1):
                page_sections = self._extract_sections_from_page(
                    page, page_num, page_width, page_height
                )
                all_sections.extend(page_sections)

        logger.info(
            "Found %d sections across %d pages in %s",
            len(all_sections),
            page_count,
            pdf_path.name,
        )

        return PdfTemplate(
            file_name=pdf_path.name,
            sections=all_sections,
            page_count=page_count,
            page_width=page_width,
            page_height=page_height,
        )

    def _extract_sections_from_page(
        self,
        page,
        page_number: int,
        page_width: float,
        page_height: float,
    ) -> list[TemplateSection]:
        """Extract sections from a single PDF page by analyzing text element fonts."""
        words = page.extract_words(extra_attrs=["fontname", "size"])
        if not words:
            return []

        # Compute median font size to detect headers
        font_sizes = [float(w.get("size", 10)) for w in words]
        median_size = sorted(font_sizes)[len(font_sizes) // 2]
        header_threshold = median_size * _HEADER_FONT_SIZE_RATIO

        # Group words into lines by y-coordinate proximity
        text_lines = self._group_words_into_lines(words)

        # Identify header lines (lines where dominant font size exceeds threshold)
        headers: list[dict] = []
        body_lines: list[dict] = []

        for line_info in text_lines:
            if line_info["max_size"] >= header_threshold:
                headers.append(line_info)
            else:
                body_lines.append(line_info)

        if not headers:
            # No detectable headers — treat entire page as one section
            all_text = page.extract_text() or ""
            has_content = bool(all_text.strip())
            return [
                TemplateSection(
                    name=f"Page {page_number}",
                    bbox=BoundingBox(0, 0, page_width, page_height),
                    page_number=page_number,
                    max_chars=_estimate_max_chars(
                        BoundingBox(0, 0, page_width, page_height),
                        median_size,
                    ),
                    font_size=median_size,
                    is_empty=not has_content,
                )
            ]

        # Build sections: each header → content region until next header or page end
        sections: list[TemplateSection] = []

        for i, header in enumerate(headers):
            header_name = header["text"].strip()
            header_bottom = header["bottom"]

            # Region extends from header bottom to next header top (or page bottom)
            if i + 1 < len(headers):
                region_bottom = headers[i + 1]["top"] - 2
            else:
                region_bottom = page_height - 20  # Leave margin

            region_top = header_bottom + 2
            content_bbox = BoundingBox(
                x0=20,  # Left margin
                y0=region_top,
                x1=page_width - 20,  # Right margin
                y1=region_bottom,
            )

            # Check if any body text exists in this region
            region_has_content = any(
                region_top <= bl["top"] <= region_bottom for bl in body_lines
            )

            font_size = median_size
            max_chars = _estimate_max_chars(content_bbox, font_size)

            sections.append(
                TemplateSection(
                    name=header_name,
                    bbox=content_bbox,
                    page_number=page_number,
                    max_chars=max_chars,
                    font_size=font_size,
                    is_empty=not region_has_content,
                )
            )

        return sections

    def _group_words_into_lines(self, words: list[dict]) -> list[dict]:
        """Group words by y-coordinate proximity into logical text lines."""
        if not words:
            return []

        sorted_words = sorted(words, key=lambda w: (float(w["top"]), float(w["x0"])))
        lines: list[dict] = []
        current_line_words: list[dict] = [sorted_words[0]]
        current_top = float(sorted_words[0]["top"])

        for word in sorted_words[1:]:
            word_top = float(word["top"])
            # Same line if y-coordinates are within 3 points
            if abs(word_top - current_top) <= 3:
                current_line_words.append(word)
            else:
                lines.append(self._build_line_info(current_line_words))
                current_line_words = [word]
                current_top = word_top

        if current_line_words:
            lines.append(self._build_line_info(current_line_words))

        return lines

    def _build_line_info(self, words: list[dict]) -> dict:
        """Aggregate a list of words into a single line descriptor."""
        text = " ".join(w["text"] for w in words)
        sizes = [float(w.get("size", 10)) for w in words]
        return {
            "text": text,
            "top": min(float(w["top"]) for w in words),
            "bottom": max(float(w["bottom"]) for w in words),
            "max_size": max(sizes),
            "avg_size": sum(sizes) / len(sizes),
        }
