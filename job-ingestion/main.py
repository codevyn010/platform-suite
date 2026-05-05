#!/usr/bin/env python3
"""Job scraper entry point.

- TARGET_COUNTRY: set to 'kenya' or 'zambia' to run only that country.
  Leave unset to run all known countries.
"""
import os
import sys
from pathlib import Path

# Ensure project root is on sys.path
_ROOT = Path(__file__).resolve().parent
if str(_ROOT) not in sys.path:
    sys.path.insert(0, str(_ROOT))

# Load .env before any config imports
from dotenv import load_dotenv
load_dotenv(_ROOT / ".env")

import logging
from core.logging_setup import configure_logging

configure_logging()
_log = logging.getLogger(__name__)

# Validate TARGET_COUNTRY early so a typo gives a clear warning instead of silently running nothing.
from config.global_config import COUNTRY_REGISTRY
_raw_tc = (os.getenv("TARGET_COUNTRY") or "").strip().lower()
if _raw_tc and _raw_tc not in COUNTRY_REGISTRY:
    _log.warning(
        "Invalid TARGET_COUNTRY=%r. Must be one of %s, or leave unset to run all.",
        _raw_tc, list(COUNTRY_REGISTRY),
    )
    _raw_tc = ""
TARGET_COUNTRY = _raw_tc
if TARGET_COUNTRY:
    os.environ["TARGET_COUNTRY"] = TARGET_COUNTRY
else:
    os.environ.pop("TARGET_COUNTRY", None)

if __name__ == "__main__":
    from scripts.run_scraper import run_once
    try:
        _log.info(
            "TARGET_COUNTRY=%s (empty = all enabled countries)",
            TARGET_COUNTRY or "(all enabled)",
        )
        run_once()
        sys.exit(0)
    except KeyboardInterrupt:
        _log.info("Scraper interrupted by user. Shutting down gracefully.")
        sys.exit(130)
