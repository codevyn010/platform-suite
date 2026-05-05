
import os


def _env_bool(key: str, default: bool = False) -> bool:
    v = os.getenv(key, "").strip().lower()
    return v in ("1", "true", "yes") if v else default


def _env_int(key: str, default: int) -> int:
    """Safe int conversion: int(os.getenv('VAR', '10')) with fallback on parse error."""
    try:
        return int(os.getenv(key, str(default)))
    except (TypeError, ValueError):
        return default


# ── Country registry ──────────────────────────────────────────────────────────
# The ONLY place you need to edit when adding a new country scraper.
# Each entry must have a matching `config/{country}_config.py` that exports
# COUNTRY_CONFIG, SCRAPER_CONFIG, and PLATFORMS.
COUNTRY_REGISTRY: tuple = ('zambia', 'kenya')


SCHEDULER_CONFIG = {
    # How often the scheduler re-runs the scraper (reads the min across country configs).
    # This is the default fallback if no country config supplies schedule_interval_minutes.
    'default_interval_minutes': 1440,

    # If the scraper runs longer than this it is considered stuck in an infinite loop.
    # It will be killed and its MongoDB log marked 'stopped'.
    'max_scrape_runtime_hours': 6,

    # On failure, wait this many minutes × consecutive_failures before next retry.
    'retry_backoff_minutes': 5,

    # After this many consecutive failures the scheduler backs off to the full interval.
    'max_consecutive_failures': 3,
}

def _get_selenium_config():
    return {
        'headless':           _env_bool('SELENIUM_HEADLESS', True),
        'disable_gpu':        True,
        'no_sandbox':         True,
        'disable_dev_shm':    True,
        'page_load_timeout':  _env_int('SELENIUM_PAGE_LOAD_TIMEOUT', 45),
        'implicit_wait':      _env_int('SELENIUM_IMPLICIT_WAIT', 3),
        'page_load_strategy': 'eager',
        # Prevent Chrome from loading images — faster page loads.
        # Set SCRAPER_BLOCK_IMAGES=0 to re-enable (e.g. for debugging).
        'block_images':       _env_bool('SCRAPER_BLOCK_IMAGES', True),
    }


SELENIUM_CONFIG = _get_selenium_config()


def _get_enabled_countries() -> dict:
    """Derive which countries are active from TARGET_COUNTRY.

    TARGET_COUNTRY=zambia  → only Zambia
    TARGET_COUNTRY=kenya   → only Kenya
    unset / empty          → all known countries (COUNTRY_REGISTRY)
    """
    target = (os.getenv('TARGET_COUNTRY') or '').strip().lower()
    if target in COUNTRY_REGISTRY:
        return {k: (k == target) for k in COUNTRY_REGISTRY}
    return {k: True for k in COUNTRY_REGISTRY}


ENABLED_COUNTRIES = _get_enabled_countries()

# Shared defaults merged into each country’s SCRAPER_CONFIG in kenya_config / zambia_config.
SCRAPER_CONFIG_BASE = {
    'schedule_interval_minutes': 1440,
    'deep_scrape': True,
}

# Each field with 'source_fields' maps raw parser keys to canonical DB field names.
# First non-empty value wins. Fields without 'source_fields' are set by the storage layer.
JOB_SCHEMA = {
    'title': {
        'type': 'str',
        'required': True,
        'description': 'Job title',
        'source_fields': ['title'],
    },
    'employer': {
        'type': 'str',
        'required': False,
        'description': 'Hiring company or organization',
        'source_fields': ['company', 'employer'],
    },
    'location': {
        'type': 'str',
        'required': False,
        'description': 'Job location (city, region, country)',
        'source_fields': ['location'],
    },
    'employment_type': {
        'type': 'str',
        'required': False,
        'description': 'Full-time, Part-time, Contract, Internship, etc.',
        'source_fields': ['employment_type'],
    },
    'category': {
        'type': 'str',
        'required': False,
        'description': 'Job category or sector',
        'source_fields': ['category'],
    },
    'salary_text': {
        'type': 'str',
        'required': False,
        'description': 'Salary information as free text',
        'source_fields': ['salary', 'salary_text'],
    },
    'education': {
        'type': 'str',
        'required': False,
        'description': 'Minimum education qualification',
        'source_fields': ['education'],
    },
    'experience': {
        'type': 'str',
        'required': False,
        'description': 'Required work experience',
        'source_fields': ['experience'],
    },
    'description': {
        'type': 'str',
        'required': False,
        'description': 'Full job description text',
        'source_fields': [
            'job_description_and_requirements',
            'full_description',
            'description',
            'job_summary',
            'short_description',
        ],
    },
    'requirements': {
        'type': 'str',
        'required': False,
        'description': 'Job requirements and qualifications section text',
        'source_fields': ['requirements', 'job_requirements'],
    },
    'posted_date': {
        'type': 'str',
        'required': False,
        'description': 'Date job was posted (ISO YYYY-MM-DD)',
        'source_fields': ['posted_date'],
    },
    'closing_date': {
        'type': 'str',
        'required': False,
        'description': 'Application deadline (ISO YYYY-MM-DD)',
        'source_fields': ['closing_date', 'expiry_date'],
    },
    'application_url': {
        'type': 'str',
        'required': False,
        'description': 'URL to apply for the job',
        'source_fields': ['application_url'],
    },
    'source_platform': {
        'type': 'str',
        'required': True,
        'description': 'Platform key where the job was scraped',
    },
    'job_fingerprint': {
        'type': 'str',
        'required': True,
        'description': 'SHA-256 hash of title|company|location for deduplication',
    },
    'composite_score': {
        'type': 'float',
        'required': True,
        'description': 'Quality score; higher means richer data; used in upsert logic',
    },
    'sources': {
        'type': 'list',
        'required': True,
        'description': 'Array of {platform, url, last_seen, scrape_run_id} entries',
    },
    'scraped_at': {
        'type': 'datetime',
        'required': True,
        'description': 'UTC timestamp when the job was first scraped in this run',
    },
    'created_at': {
        'type': 'datetime',
        'required': True,
        'description': 'UTC timestamp when the document was first inserted',
    },
    'updated_at': {
        'type': 'datetime',
        'required': True,
        'description': 'UTC timestamp of the most recent update',
    },
    'last_checked_at': {
        'type': 'datetime',
        'required': True,
        'description': 'UTC timestamp of the last scrape run that touched this document',
    },
    'is_active': {
        'type': 'bool',
        'required': False,
        'description': (
            'False when closing_date is in the past (expired). '
            'True for active/open jobs or jobs with no closing_date. '
            'Soft-delete flag — document is retained for historical records.'
        ),
    },
}
