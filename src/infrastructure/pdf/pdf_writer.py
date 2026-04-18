from __future__ import annotations

import io
import logging
from pathlib import Path

from PyPDF2 import PdfReader, PdfWriter as PyPdfWriter
from reportlab.lib.pagesizes import letter
from reportlab.lib.units import inch
from reportlab.pdfgen import canvas

from src.domain.entities.pdf_template import PdfTemplate
from src.domain.entities.section_mapping import SectionMapping

logger = logging.getLogger(__name__)

_BULLET_CHAR = "•"
_INDENT_POINTS = 15.0


def _wrap_text(text: str, max_width: float, font_name: str, font_size: float) -> list[str]:
    """Word-wrap text to fit within a given width.

    Uses a conservative character-width estimate since reportlab's
    stringWidth is unavailable without a canvas context.
    """
    # Average character width at the given font size (Helvetica-like)
    avg_char_width = font_size * 0.5
    chars_per_line = max(10, int(max_width / avg_char_width))

    lines: list[str] = []
    for paragraph in text.split("\n"):
        paragraph = paragraph.strip()
        if not paragraph:
            lines.append("")
            continue

        # Handle bullet points: preserve bullet prefix on first line
        is_bullet = paragraph.startswith(("- ", "• ", "* ", "○ "))
        if is_bullet:
            prefix = f"  {_BULLET_CHAR} "
            paragraph = paragraph[2:].strip()
            effective_chars = chars_per_line - len(prefix)
        else:
            prefix = ""
            effective_chars = chars_per_line

        words = paragraph.split()
        current_line = prefix
        first_line = True

        for word in words:
            test_line = f"{current_line} {word}" if current_line.strip() else f"{prefix}{word}" if first_line else word
            if len(test_line) <= (effective_chars + len(prefix) if first_line else chars_per_line):
                current_line = test_line
            else:
                if current_line.strip():
                    lines.append(current_line)
                current_line = f"    {word}" if is_bullet else word
                first_line = False

        if current_line.strip():
            lines.append(current_line)

    return lines


class ReportLabContentInjector:
    """Injects mapped content into a PDF template using reportlab overlay.

    Strategy:
    1. Read the original PDF template with PyPDF2
    2. For each page, create a reportlab canvas overlay with the injected text
    3. Merge the overlay onto the original page
    4. Output the combined PDF as bytes

    The original template layout is fully preserved — text is only added
    to the identified section regions.
    """

    def __init__(
        self,
        font_name: str = "Helvetica",
        font_size: float = 10.0,
        line_spacing: float = 1.3,
    ) -> None:
        self._font_name = font_name
        self._font_size = font_size
        self._line_spacing = line_spacing

    def inject(
        self,
        pdf_path: Path,
        template: PdfTemplate,
        mappings: list[SectionMapping],
    ) -> bytes:
        logger.info(
            "Injecting %d sections into %s",
            len(mappings),
            pdf_path.name,
        )

        original_reader = PdfReader(str(pdf_path))
        output_writer = PyPdfWriter()

        # Group mappings by page number
        mappings_by_page: dict[int, list[SectionMapping]] = {}
        for mapping in mappings:
            page_num = mapping.template_section.page_number
            mappings_by_page.setdefault(page_num, []).append(mapping)

        for page_idx, original_page in enumerate(original_reader.pages):
            page_number = page_idx + 1
            page_mappings = mappings_by_page.get(page_number, [])

            if page_mappings:
                overlay_bytes = self._create_overlay(
                    page_mappings,
                    template.page_width,
                    template.page_height,
                )
                overlay_reader = PdfReader(io.BytesIO(overlay_bytes))
                original_page.merge_page(overlay_reader.pages[0])

            output_writer.add_page(original_page)

        output_buffer = io.BytesIO()
        output_writer.write(output_buffer)
        output_buffer.seek(0)

        logger.info("PDF injection complete: %d pages written", len(original_reader.pages))
        return output_buffer.read()

    def _create_overlay(
        self,
        mappings: list[SectionMapping],
        page_width: float,
        page_height: float,
    ) -> bytes:
        """Create a transparent PDF overlay with text positioned at section bounding boxes."""
        overlay_buffer = io.BytesIO()
        overlay_canvas = canvas.Canvas(overlay_buffer, pagesize=(page_width, page_height))
        overlay_canvas.setFont(self._font_name, self._font_size)

        for mapping in mappings:
            content = mapping.injected_content or mapping.source_section.content
            if not content.strip():
                continue

            bbox = mapping.template_section.bbox
            font_size = mapping.template_section.font_size or self._font_size

            overlay_canvas.setFont(self._font_name, font_size)

            # pdfplumber y-coordinates are top-down; reportlab y-coordinates are bottom-up
            content_width = bbox.width - 10  # Small internal padding
            wrapped_lines = _wrap_text(content, content_width, self._font_name, font_size)

            line_height = font_size * self._line_spacing
            # Start writing from the top of the section region
            # Convert from pdfplumber coords (top-down) to reportlab coords (bottom-up)
            start_y = page_height - bbox.y0 - font_size - 5
            start_x = bbox.x0 + 5  # Small left padding

            for line_idx, line in enumerate(wrapped_lines):
                y_pos = start_y - (line_idx * line_height)
                # Stop if we've exceeded the section boundary
                if y_pos < (page_height - bbox.y1):
                    logger.warning(
                        "Content truncated in section '%s' — exceeded bounding box",
                        mapping.template_section.name,
                    )
                    break
                overlay_canvas.drawString(start_x, y_pos, line)

        overlay_canvas.save()
        overlay_buffer.seek(0)
        return overlay_buffer.read()
