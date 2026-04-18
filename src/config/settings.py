from __future__ import annotations

from pydantic_settings import BaseSettings


class BotSettings(BaseSettings):
    """Application configuration loaded from environment variables.

    Prefix: COPYPASTE_ (e.g., COPYPASTE_SEMANTIC_THRESHOLD=0.7)
    """

    model_config = {"env_prefix": "COPYPASTE_"}

    # Matching
    semantic_threshold: float = 0.65
    fuzzy_threshold: int = 70
    use_semantic_matching: bool = True

    # Summarization
    max_summary_sentences: int = 5
    professional_tone: bool = True

    # PDF rendering
    default_font_size: float = 10.0
    default_font_name: str = "Helvetica"
    line_spacing_multiplier: float = 1.3
    bullet_indent_points: float = 15.0

    # Google Docs (optional)
    google_credentials_path: str = ""
    google_token_path: str = "token.json"

    # Web server
    web_host: str = "0.0.0.0"
    web_port: int = 8000
    max_upload_size_mb: int = 50

    # Logging
    log_level: str = "INFO"
