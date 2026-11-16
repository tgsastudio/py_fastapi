import logging

from app.core.config import settings


def configure_logging() -> None:
    """Configure root logging once for the application."""
    logging.basicConfig(
        level=settings.log_level.upper(),
        format="%(asctime)s %(levelname)s %(name)s %(message)s",
        force=True,
    )
