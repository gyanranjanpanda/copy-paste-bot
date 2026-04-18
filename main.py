"""Copy-Paste Bot — Document Automation Entry Point.

Usage:
    CLI:  python main.py cli fill --source doc.docx --template template.pdf --output filled.pdf
    Web:  python main.py web
"""
from __future__ import annotations

import sys
import logging


def main() -> None:
    logging.basicConfig(
        level=logging.INFO,
        format="%(asctime)s [%(levelname)s] %(name)s: %(message)s",
        datefmt="%H:%M:%S",
    )

    if len(sys.argv) > 1 and sys.argv[1] == "web":
        import uvicorn
        from src.config.settings import BotSettings

        settings = BotSettings()
        sys.argv = sys.argv[:1]  # Reset argv so uvicorn doesn't see "web"
        uvicorn.run(
            "src.interfaces.web.web_handler:app",
            host=settings.web_host,
            port=settings.web_port,
            reload=True,
        )
    else:
        # Default to CLI mode
        from src.interfaces.cli.cli_handler import cli
        cli()


if __name__ == "__main__":
    main()
