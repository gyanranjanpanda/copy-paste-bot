from __future__ import annotations

import logging
from pathlib import Path

from src.domain.entities.source_document import SourceDocument
from src.infrastructure.parsers.docx_parser import DocxContentExtractor

logger = logging.getLogger(__name__)


class GoogleDocsContentExtractor:
    """Extracts content from Google Docs via exported DOCX files.

    Strategy: Google Docs can be exported as DOCX through the Drive API
    or manually. This extractor accepts the exported DOCX and delegates
    parsing to the DocxContentExtractor.

    For direct API access, set COPYPASTE_GOOGLE_CREDENTIALS_PATH to a
    service account JSON file. The API-based extraction downloads the doc
    as DOCX to a temp file, then parses it.
    """

    def __init__(self, credentials_path: str = "") -> None:
        self._credentials_path = credentials_path
        self._docx_extractor = DocxContentExtractor()

    def extract(self, source_path: Path) -> SourceDocument:
        """Extract from a locally-exported Google Docs DOCX file.

        If source_path is a Google Docs URL (starts with https://docs.google.com),
        attempts API-based download first. Otherwise treats it as a local DOCX export.
        """
        source_str = str(source_path)

        if source_str.startswith("https://docs.google.com"):
            return self._extract_via_api(source_str)

        logger.info("Parsing Google Docs export (DOCX): %s", source_path.name)
        return self._docx_extractor.extract(source_path)

    def _extract_via_api(self, docs_url: str) -> SourceDocument:
        """Download Google Doc as DOCX via API and parse it.

        Requires google-api-python-client and valid credentials.
        """
        try:
            import re
            import tempfile

            from google.oauth2.service_account import Credentials
            from googleapiclient.discovery import build
            from googleapiclient.http import MediaIoBaseDownload

            doc_id_match = re.search(r"/d/([a-zA-Z0-9_-]+)", docs_url)
            if not doc_id_match:
                raise ValueError(f"Cannot extract document ID from URL: {docs_url}")

            doc_id = doc_id_match.group(1)
            logger.info("Fetching Google Doc via API: %s", doc_id)

            credentials = Credentials.from_service_account_file(
                self._credentials_path,
                scopes=["https://www.googleapis.com/auth/drive.readonly"],
            )
            drive_service = build("drive", "v3", credentials=credentials)

            # Export as DOCX
            request = drive_service.files().export_media(
                fileId=doc_id,
                mimeType="application/vnd.openxmlformats-officedocument.wordprocessingml.document",
            )

            with tempfile.NamedTemporaryFile(suffix=".docx", delete=False) as tmp:
                downloader = MediaIoBaseDownload(tmp, request)
                done = False
                while not done:
                    _, done = downloader.next_chunk()
                tmp_path = Path(tmp.name)

            document = self._docx_extractor.extract(tmp_path)
            tmp_path.unlink(missing_ok=True)
            return document

        except ImportError:
            raise RuntimeError(
                "Google API dependencies not installed. "
                "Install with: pip install 'copy-paste-bot[google]'"
            )

    def supports_format(self, file_extension: str) -> bool:
        return file_extension.lower() in (".docx", ".gdoc")
