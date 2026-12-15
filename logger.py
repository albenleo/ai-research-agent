import logging
from datetime import datetime
from pathlib import Path

from config import LOG_LEVEL

LOGS_DIR = Path(__file__).parent / "logs"
LOGS_DIR.mkdir(parents=True, exist_ok=True)
LOG_FILE = LOGS_DIR / f"{datetime.now():%Y-%m-%d_%H-%M-%S-%f}.log"

LOG_FORMAT = "%(asctime)s | %(levelname)s | %(name)s | %(message)s"


def _build_logger() -> logging.Logger:
    """Configure and return the application logger with console and file handlers."""
    app_logger = logging.getLogger("research_agent")
    level = getattr(logging, LOG_LEVEL, logging.INFO)
    app_logger.setLevel(level)
    app_logger.propagate = False

    if not app_logger.handlers:
        formatter = logging.Formatter(LOG_FORMAT)

        stream_handler = logging.StreamHandler()
        stream_handler.setLevel(level)
        stream_handler.setFormatter(formatter)

        file_handler = logging.FileHandler(LOG_FILE, encoding="utf-8")
        file_handler.setLevel(level)
        file_handler.setFormatter(formatter)

        app_logger.addHandler(stream_handler)
        app_logger.addHandler(file_handler)

    return app_logger


logger = _build_logger()
