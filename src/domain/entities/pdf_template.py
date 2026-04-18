from __future__ import annotations

from dataclasses import dataclass, field


@dataclass(frozen=True)
class BoundingBox:
    """Spatial coordinates for a region within a PDF page.

    Origin is top-left corner. All units are PDF points (1/72 inch).
    """

    x0: float
    y0: float
    x1: float
    y1: float

    @property
    def width(self) -> float:
        return self.x1 - self.x0

    @property
    def height(self) -> float:
        return self.y1 - self.y0

    @property
    def area(self) -> float:
        return self.width * self.height


@dataclass(frozen=True)
class TemplateSection:
    """A fillable region in a PDF template.

    Identified by its header text and spatial bounding box.
    max_chars is estimated from the available space and font size.
    """

    name: str
    bbox: BoundingBox
    page_number: int
    max_chars: int
    font_size: float = 10.0
    is_empty: bool = True

    @property
    def capacity_description(self) -> str:
        if self.max_chars < 100:
            return "small"
        if self.max_chars < 500:
            return "medium"
        return "large"


@dataclass(frozen=True)
class PdfTemplate:
    """Complete structural representation of a PDF template.

    Contains all identified sections with their spatial layout.
    """

    file_name: str
    sections: list[TemplateSection]
    page_count: int
    page_width: float = 612.0  # US Letter width in points
    page_height: float = 792.0  # US Letter height in points

    @property
    def section_count(self) -> int:
        return len(self.sections)

    def sections_on_page(self, page_number: int) -> list[TemplateSection]:
        return [s for s in self.sections if s.page_number == page_number]

    def find_section_by_name(self, name: str) -> TemplateSection | None:
        """Case-insensitive lookup by section name."""
        normalized = name.strip().lower()
        for section in self.sections:
            if section.name.strip().lower() == normalized:
                return section
        return None

    @property
    def empty_sections(self) -> list[TemplateSection]:
        return [s for s in self.sections if s.is_empty]
