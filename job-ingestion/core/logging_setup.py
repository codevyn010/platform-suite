from __future__ import annotations

import logging
import os
import sys


def resolve_log_level() -> int:
    """Return a logging level constant."""
    if os.getenv("SCRAPER_DEBUG", "").strip().lower() in ("1", "true", "yes", "on"):
        return logging.DEBUG
    name = (os.getenv("LOG_LEVEL") or "INFO").strip().upper()
    return getattr(logging, name, logging.INFO)


def configure_logging(level: int | None = None) -> None:
    """Configure the root logger: stderr only, no files. Safe to call more than once."""
    lvl = level if level is not None else resolve_log_level()
    # force= requires Python 3.8+
    logging.basicConfig(
        level=lvl,
        format="%(asctime)s [%(levelname)s] %(message)s",
        datefmt="%Y-%m-%d %H:%M:%S",
        stream=sys.stderr,
        force=True,
    )
    # Quiet chatty third-party libraries (only show warnings/errors unless DEBUG)
    if lvl > logging.DEBUG:
        for noisy in (
            "urllib3",
            "selenium",
            "webdriver_manager",          # "Get LATEST chromedriver version..." noise
            "asyncio",
            "motor",
            "pymongo",
        ):
            logging.getLogger(noisy).setLevel(logging.WARNING)
