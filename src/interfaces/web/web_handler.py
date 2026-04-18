from __future__ import annotations

import io
import json
import logging
import tempfile
from pathlib import Path

from fastapi import FastAPI, File, HTTPException, UploadFile
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import HTMLResponse, JSONResponse, StreamingResponse
from fastapi.staticfiles import StaticFiles

from src.application.use_cases.fill_pdf_use_case import FillPdfUseCase
from src.config.settings import BotSettings
from src.infrastructure.matching.semantic_matcher import SemanticSectionMatcher
from src.infrastructure.parsers.docx_parser import DocxContentExtractor
from src.infrastructure.parsers.plain_text_parser import PlainTextContentExtractor
from src.infrastructure.pdf.pdf_writer import ReportLabContentInjector
from src.infrastructure.pdf.template_analyzer import PdfPlumberTemplateAnalyzer
from src.infrastructure.summarizer.text_summarizer import ExtractiveSummarizer

logger = logging.getLogger(__name__)
settings = BotSettings()

app = FastAPI(
    title="Copy-Paste Bot",
    description="Automated document-to-PDF section injection",
    version="1.0.0",
)

app.add_middleware(
    CORSMiddleware,
    allow_origins=["*"],
    allow_methods=["*"],
    allow_headers=["*"],
)

# Serve static files for the web UI
_STATIC_DIR = Path(__file__).parent / "static"
if _STATIC_DIR.exists():
    app.mount("/static", StaticFiles(directory=str(_STATIC_DIR)), name="static")


def _resolve_extractor(filename: str):
    """Select extractor based on filename extension."""
    ext = Path(filename).suffix.lower()
    if ext in (".docx", ".doc"):
        return DocxContentExtractor()
    if ext in (".txt", ".text", ".md"):
        return PlainTextContentExtractor()
    raise HTTPException(
        status_code=400,
        detail=f"Unsupported source format: {ext}. Supported: .docx, .txt, .md",
    )


def _build_use_case(source_filename: str) -> FillPdfUseCase:
    """Wire up dependencies for the fill pipeline."""
    return FillPdfUseCase(
        extractor=_resolve_extractor(source_filename),
        analyzer=PdfPlumberTemplateAnalyzer(),
        matcher=SemanticSectionMatcher(
            semantic_threshold=settings.semantic_threshold,
            fuzzy_threshold=settings.fuzzy_threshold,
            use_semantic=settings.use_semantic_matching,
        ),
        injector=ReportLabContentInjector(
            font_name=settings.default_font_name,
            font_size=settings.default_font_size,
            line_spacing=settings.line_spacing_multiplier,
        ),
        summarizer=ExtractiveSummarizer(
            max_sentences=settings.max_summary_sentences,
            professional_tone=settings.professional_tone,
        ),
    )


@app.get("/", response_class=HTMLResponse)
async def serve_ui():
    """Serve the drag-and-drop web UI."""
    index_path = _STATIC_DIR / "index.html"
    if index_path.exists():
        return HTMLResponse(content=index_path.read_text())
    return HTMLResponse(content="<h1>Copy-Paste Bot API</h1><p>Upload files via /fill endpoint</p>")


@app.post("/fill")
async def fill_pdf(
    source: UploadFile = File(..., description="Source document (DOCX, TXT)"),
    template: UploadFile = File(..., description="PDF template"),
):
    """Fill a PDF template with content from a source document.

    Returns the filled PDF as a downloadable file.
    """
    logger.info(
        "Fill request: source=%s, template=%s",
        source.filename,
        template.filename,
    )

    # Save uploaded files to temp directory
    with tempfile.TemporaryDirectory() as tmp_dir:
        tmp_path = Path(tmp_dir)

        source_path = tmp_path / (source.filename or "source.txt")
        source_path.write_bytes(await source.read())

        template_path = tmp_path / (template.filename or "template.pdf")
        template_path.write_bytes(await template.read())

        # Execute pipeline
        use_case = _build_use_case(source.filename or "source.txt")
        injection_result = use_case.execute(
            source_path=source_path,
            template_path=template_path,
        )

    output_filename = f"filled_{template.filename or 'output.pdf'}"

    return StreamingResponse(
        io.BytesIO(injection_result.output_pdf_bytes),
        media_type="application/pdf",
        headers={
            "Content-Disposition": f'attachment; filename="{output_filename}"',
            "X-Mapped-Sections": str(len(injection_result.mapped_sections)),
            "X-Unmapped-Sections": str(len(injection_result.unmapped_sections)),
            "X-Success-Rate": f"{injection_result.success_rate:.0%}",
        },
    )


@app.post("/preview")
async def preview_mappings(
    source: UploadFile = File(..., description="Source document"),
    template: UploadFile = File(..., description="PDF template"),
):
    """Preview how source sections would be mapped to PDF template sections.

    Returns a JSON report without actually filling the PDF.
    """
    with tempfile.TemporaryDirectory() as tmp_dir:
        tmp_path = Path(tmp_dir)

        source_path = tmp_path / (source.filename or "source.txt")
        source_path.write_bytes(await source.read())

        template_path = tmp_path / (template.filename or "template.pdf")
        template_path.write_bytes(await template.read())

        extractor = _resolve_extractor(source.filename or "source.txt")
        analyzer = PdfPlumberTemplateAnalyzer()
        matcher = SemanticSectionMatcher(
            semantic_threshold=settings.semantic_threshold,
            use_semantic=settings.use_semantic_matching,
        )

        source_doc = extractor.extract(source_path)
        pdf_template = analyzer.analyze(template_path)
        mappings = matcher.match(source_doc, pdf_template)

    mapped_source_names = {m.source_section.name for m in mappings}

    return JSONResponse(content={
        "source": {
            "file": source.filename,
            "sections": [
                {
                    "name": s.name,
                    "type": s.section_type.value,
                    "chars": s.char_count,
                    "date": s.date.isoformat() if s.date else None,
                }
                for s in source_doc.sections
            ],
        },
        "template": {
            "file": template.filename,
            "pages": pdf_template.page_count,
            "sections": [
                {
                    "name": s.name,
                    "page": s.page_number,
                    "capacity": s.max_chars,
                    "is_empty": s.is_empty,
                }
                for s in pdf_template.sections
            ],
        },
        "mappings": [
            {
                "source": m.source_section.name,
                "template": m.template_section.name,
                "confidence": round(m.confidence, 2),
                "needs_summarization": m.needs_summarization,
            }
            for m in mappings
        ],
        "unmapped": [
            s.name for s in source_doc.sections
            if s.name not in mapped_source_names
        ],
    })


@app.post("/analyze-template")
async def analyze_template(
    template: UploadFile = File(..., description="PDF template to analyze"),
):
    """Analyze a PDF template and return its detected sections."""
    with tempfile.TemporaryDirectory() as tmp_dir:
        template_path = Path(tmp_dir) / (template.filename or "template.pdf")
        template_path.write_bytes(await template.read())

        analyzer = PdfPlumberTemplateAnalyzer()
        pdf_template = analyzer.analyze(template_path)

    return JSONResponse(content={
        "file": template.filename,
        "pages": pdf_template.page_count,
        "sections": [
            {
                "name": s.name,
                "page": s.page_number,
                "max_chars": s.max_chars,
                "capacity": s.capacity_description,
                "is_empty": s.is_empty,
            }
            for s in pdf_template.sections
        ],
    })


@app.post("/analyze-source")
async def analyze_source(
    source: UploadFile = File(..., description="Source document to analyze"),
):
    """Analyze a source document and return its parsed sections."""
    with tempfile.TemporaryDirectory() as tmp_dir:
        source_path = Path(tmp_dir) / (source.filename or "source.txt")
        source_path.write_bytes(await source.read())

        extractor = _resolve_extractor(source.filename or "source.txt")
        source_doc = extractor.extract(source_path)

    return JSONResponse(content={
        "file": source.filename,
        "section_count": source_doc.section_count,
        "has_dates": source_doc.has_date_entries,
        "sections": [
            {
                "name": s.name,
                "type": s.section_type.value,
                "chars": s.char_count,
                "date": s.date.isoformat() if s.date else None,
                "preview": s.content[:200],
            }
            for s in source_doc.sections
        ],
    })
