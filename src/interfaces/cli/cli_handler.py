from __future__ import annotations

import json
import logging
import sys
from pathlib import Path

import click

from src.application.use_cases.fill_pdf_use_case import FillPdfUseCase
from src.config.settings import BotSettings
from src.infrastructure.matching.semantic_matcher import SemanticSectionMatcher
from src.infrastructure.parsers.docx_parser import DocxContentExtractor
from src.infrastructure.parsers.google_docs_parser import GoogleDocsContentExtractor
from src.infrastructure.parsers.plain_text_parser import PlainTextContentExtractor
from src.infrastructure.pdf.pdf_writer import ReportLabContentInjector
from src.infrastructure.pdf.template_analyzer import PdfPlumberTemplateAnalyzer
from src.infrastructure.summarizer.text_summarizer import ExtractiveSummarizer

logger = logging.getLogger(__name__)


def _resolve_extractor(source_path: Path, settings: BotSettings):
    """Select the correct content extractor based on file extension."""
    extension = source_path.suffix.lower()

    extractors = [
        DocxContentExtractor(),
        PlainTextContentExtractor(),
        GoogleDocsContentExtractor(credentials_path=settings.google_credentials_path),
    ]

    for extractor in extractors:
        if extractor.supports_format(extension):
            return extractor

    raise click.BadParameter(
        f"Unsupported source format: {extension}. "
        f"Supported: .docx, .doc, .txt, .text, .md"
    )


def _build_use_case(source_path: Path, settings: BotSettings) -> FillPdfUseCase:
    """Wire up all dependencies and construct the FillPdfUseCase."""
    extractor = _resolve_extractor(source_path, settings)
    analyzer = PdfPlumberTemplateAnalyzer()
    matcher = SemanticSectionMatcher(
        semantic_threshold=settings.semantic_threshold,
        fuzzy_threshold=settings.fuzzy_threshold,
        use_semantic=settings.use_semantic_matching,
    )
    injector = ReportLabContentInjector(
        font_name=settings.default_font_name,
        font_size=settings.default_font_size,
        line_spacing=settings.line_spacing_multiplier,
    )
    summarizer = ExtractiveSummarizer(
        max_sentences=settings.max_summary_sentences,
        professional_tone=settings.professional_tone,
    )

    return FillPdfUseCase(
        extractor=extractor,
        analyzer=analyzer,
        matcher=matcher,
        injector=injector,
        summarizer=summarizer,
    )


@click.group()
@click.option("--verbose", "-v", is_flag=True, help="Enable verbose logging")
def cli(verbose: bool) -> None:
    """📋 Copy-Paste Bot — Automated document-to-PDF section injection."""
    log_level = logging.DEBUG if verbose else logging.INFO
    logging.basicConfig(
        level=log_level,
        format="%(asctime)s [%(levelname)s] %(name)s: %(message)s",
        datefmt="%H:%M:%S",
    )


@cli.command()
@click.option(
    "--source", "-s",
    required=True,
    type=click.Path(exists=True, path_type=Path),
    help="Source document (DOCX, TXT, or Google Docs export)",
)
@click.option(
    "--template", "-t",
    required=True,
    type=click.Path(exists=True, path_type=Path),
    help="PDF template with predefined sections",
)
@click.option(
    "--output", "-o",
    required=True,
    type=click.Path(path_type=Path),
    help="Output path for the filled PDF",
)
@click.option(
    "--no-summarize",
    is_flag=True,
    default=False,
    help="Disable auto-summarization of oversized content",
)
def fill(source: Path, template: Path, output: Path, no_summarize: bool) -> None:
    """Fill a PDF template with content from a source document."""
    settings = BotSettings()
    use_case = _build_use_case(source, settings)

    click.echo(f"📄 Source:   {source.name}")
    click.echo(f"📋 Template: {template.name}")
    click.echo(f"💾 Output:   {output}")
    click.echo()

    with click.progressbar(length=4, label="Processing") as progress:
        progress.update(1)  # Extracting

        result = use_case.execute(
            source_path=source,
            template_path=template,
            enable_summarization=not no_summarize,
        )

        progress.update(3)  # Remaining steps

    # Write output
    output.parent.mkdir(parents=True, exist_ok=True)
    output.write_bytes(result.output_pdf_bytes)

    # Report
    click.echo()
    click.echo(click.style("✅ Fill complete!", fg="green", bold=True))
    click.echo(f"   Mapped:   {len(result.mapped_sections)} sections")
    click.echo(f"   Unmapped: {len(result.unmapped_sections)} sections")
    click.echo(f"   Success:  {result.success_rate:.0%}")

    if result.unmapped_sections:
        click.echo()
        click.echo(click.style("⚠️  Unmapped sections:", fg="yellow"))
        for um in result.unmapped_sections:
            msg = f"   • {um.section.name}"
            if um.best_candidate:
                msg += f" (closest match: '{um.best_candidate}' at {um.best_score:.0%})"
            click.echo(msg)

    if result.warnings:
        click.echo()
        click.echo(click.style("⚡ Warnings:", fg="yellow"))
        for warning in result.warnings:
            click.echo(f"   {warning}")

    click.echo(f"\n📁 Output saved to: {output}")


@cli.command()
@click.option(
    "--template", "-t",
    required=True,
    type=click.Path(exists=True, path_type=Path),
    help="PDF template to analyze",
)
@click.option("--json-output", "-j", is_flag=True, help="Output as JSON")
def analyze(template: Path, json_output: bool) -> None:
    """Analyze a PDF template and show detected sections."""
    analyzer = PdfPlumberTemplateAnalyzer()
    pdf_template = analyzer.analyze(template)

    if json_output:
        sections_data = [
            {
                "name": s.name,
                "page": s.page_number,
                "max_chars": s.max_chars,
                "capacity": s.capacity_description,
                "is_empty": s.is_empty,
                "bbox": {
                    "x0": s.bbox.x0,
                    "y0": s.bbox.y0,
                    "x1": s.bbox.x1,
                    "y1": s.bbox.y1,
                },
            }
            for s in pdf_template.sections
        ]
        click.echo(json.dumps(sections_data, indent=2))
        return

    click.echo(click.style(f"📋 Template: {template.name}", bold=True))
    click.echo(f"   Pages: {pdf_template.page_count}")
    click.echo(f"   Sections: {pdf_template.section_count}")
    click.echo()

    for section in pdf_template.sections:
        status = "🟢 empty" if section.is_empty else "🔵 has content"
        click.echo(
            f"   [{section.page_number}] {section.name} "
            f"— {section.capacity_description} ({section.max_chars} chars) {status}"
        )


@cli.command()
@click.option(
    "--source", "-s",
    required=True,
    type=click.Path(exists=True, path_type=Path),
    help="Source document to preview",
)
@click.option("--json-output", "-j", is_flag=True, help="Output as JSON")
def preview(source: Path, json_output: bool) -> None:
    """Preview the parsed structure of a source document."""
    settings = BotSettings()
    extractor = _resolve_extractor(source, settings)
    document = extractor.extract(source)

    if json_output:
        sections_data = [
            {
                "name": s.name,
                "type": s.section_type.value,
                "char_count": s.char_count,
                "date": s.date.isoformat() if s.date else None,
                "content_preview": s.content[:200],
            }
            for s in document.sections
        ]
        click.echo(json.dumps(sections_data, indent=2))
        return

    click.echo(click.style(f"📄 Source: {source.name}", bold=True))
    click.echo(f"   Sections: {document.section_count}")
    click.echo(f"   Has dates: {'Yes' if document.has_date_entries else 'No'}")
    click.echo()

    for section in document.sections:
        date_str = f" 📅 {section.date}" if section.date else ""
        preview_text = section.content[:80].replace("\n", " ")
        click.echo(
            f"   [{section.section_type.value}] {section.name}{date_str}"
        )
        click.echo(f"      {preview_text}...")
        click.echo()


if __name__ == "__main__":
    cli()
