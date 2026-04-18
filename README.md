# Copy-Paste Bot 📋

Automated document-to-PDF section injection bot. Takes structured content from a source document (DOCX, TXT, Google Docs export) and maps it into a PDF template section-by-section.

## Features

- **Multi-format parsing**: DOCX, plain text, Markdown, Google Docs exports
- **Semantic section matching**: Uses sentence-transformers + fuzzy matching to map source → template sections
- **Auto-summarization**: Long content is automatically shortened to fit PDF section capacity
- **Day-wise injection**: Chronological log mapping for internship logs, journals, PR logs
- **Dual interface**: CLI for automation, Web UI for visual use
- **Professional tone**: Auto-polished summaries suitable for placement documents

## Quick Start

```bash
# Install
cd copy-paste-bot
pip install -e ".[dev]"

# CLI: Fill a PDF template
python main.py fill --source content.docx --template template.pdf --output filled.pdf

# CLI: Analyze a template
python main.py analyze --template template.pdf

# CLI: Preview parsed source
python main.py preview --source content.docx

# Web UI
python main.py web
# Open http://localhost:8000
```

## CLI Commands

| Command | Description |
|---------|-------------|
| `fill -s SOURCE -t TEMPLATE -o OUTPUT` | Fill PDF template with source content |
| `analyze -t TEMPLATE` | Show detected sections in a PDF template |
| `preview -s SOURCE` | Show parsed structure of a source document |

## Web API Endpoints

| Endpoint | Method | Description |
|----------|--------|-------------|
| `/` | GET | Web UI with drag-and-drop |
| `/fill` | POST | Upload source + template, download filled PDF |
| `/preview` | POST | Preview section mappings as JSON |
| `/analyze-template` | POST | Analyze PDF template sections |
| `/analyze-source` | POST | Analyze source document sections |

## Architecture

```
src/
├── domain/           ← Pure entities, no dependencies
├── application/      ← Use cases (FillPdfUseCase)
├── infrastructure/   ← Parsers, PDF tools, matcher, summarizer
├── interfaces/       ← CLI (click), Web (FastAPI)
└── config/           ← Pydantic settings
```

## Configuration (Environment Variables)

| Variable | Default | Description |
|----------|---------|-------------|
| `COPYPASTE_SEMANTIC_THRESHOLD` | 0.65 | Min confidence for semantic matching |
| `COPYPASTE_USE_SEMANTIC_MATCHING` | true | Enable/disable sentence-transformers |
| `COPYPASTE_MAX_SUMMARY_SENTENCES` | 5 | Max sentences in auto-summaries |
| `COPYPASTE_DEFAULT_FONT_SIZE` | 10.0 | Font size for injected text |
| `COPYPASTE_WEB_PORT` | 8000 | Web server port |

## Testing

```bash
pip install -e ".[dev]"
pytest -v --cov=src
```
