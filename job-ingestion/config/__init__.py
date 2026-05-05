"""Public re-exports for `from config import …`.

Country-specific configs (COUNTRY_CONFIG, SCRAPER_CONFIG, PLATFORMS) are NOT
re-exported here.  Import them directly, e.g.:

    from config.zambia_config import COUNTRY_CONFIG, SCRAPER_CONFIG, PLATFORMS

This keeps __init__.py free of hardcoded country names — adding a new country
only requires editing COUNTRY_REGISTRY in global_config.py.
"""

from .global_config import (
    COUNTRY_REGISTRY,
    ENABLED_COUNTRIES,
    JOB_SCHEMA,
    SCRAPER_CONFIG_BASE,
    SELENIUM_CONFIG,
)

__all__ = [
    "COUNTRY_REGISTRY",
    "ENABLED_COUNTRIES",
    "JOB_SCHEMA",
    "SCRAPER_CONFIG_BASE",
    "SELENIUM_CONFIG",
]
