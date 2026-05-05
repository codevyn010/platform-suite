"""Kenya config. Override via env: KENYA_CUTOFF_DAYS, KENYA_MAX_JOBS_PER_PLATFORM, etc."""
from doctest import FAIL_FAST
import os
from datetime import datetime, timezone, timedelta
from unittest import TestResult

from config.global_config import SCRAPER_CONFIG_BASE


def _env_int(key: str, default: int) -> int:
    try:
        return int(os.getenv(key, str(default)))
    except (TypeError, ValueError):
        return default


def _env_str(key: str, default: str | None) -> str | None:
    """Safe string: returns default if env unset or empty."""
    v = os.getenv(key)
    return v.strip() if v and v.strip() else default


def _resolve_cutoff_date() -> str | None:
    """Resolve the bootstrap cutoff date for Kenya's first-ever run.

    This value is only used when MongoDB has no saved scrape state yet
    (i.e. the very first run).  From the second run onward, _resolve_incremental_cutoff
    in run_scraper.py takes over using the MongoDB-persisted last run date —
    no env vars or manual intervention required.

    Priority:
      1. KENYA_CUTOFF_DAYS=N  — cutoff = today − N days.
         Set to 'none' / 'all' to disable the bootstrap cutoff entirely.
      2. Neither set — defaults to 1 day back (same as Zambia), so the
         first run only fetches recently posted jobs rather than the full archive.
    """
    v = os.getenv('KENYA_CUTOFF_DAYS')
    if v is not None:
        s = str(v).strip().lower()
        if s in ('', 'none', 'off', 'all', 'unlimited'):
            return None   # user explicitly disabled bootstrap cutoff
        try:
            n = int(s)
            if n >= 0:
                return (datetime.now(timezone.utc).date() - timedelta(days=n)).isoformat()
        except (TypeError, ValueError):
            pass
    # Default bootstrap: 1 day back — safe for daily scheduled runs.
    # MongoDB state takes over automatically after the first successful run.
    return (datetime.now(timezone.utc).date() - timedelta(days=1)).isoformat()


COUNTRY_CONFIG = {
    'country_name': 'Kenya',
    'cutoff_date': _resolve_cutoff_date(),
}

SCRAPER_CONFIG = {
    **SCRAPER_CONFIG_BASE,
    # None = no cap; scrapes until cutoff date or last page.
    # Set KENYA_MAX_JOBS_PER_PLATFORM=N in .env only for quick test runs.
    'max_jobs_per_platform': _env_int('KENYA_MAX_JOBS_PER_PLATFORM', 99999),
    # Default: 1 = process platforms one at a time so each platform's jobs are
    # streamed to MongoDB as they are scraped.  Set KENYA_THREADS > 1 only if
    # you want parallel platforms and accept that writes happen per-platform.
    'threads': _env_int('KENYA_THREADS', 1),
    'db_batch_size': _env_int('KENYA_DB_BATCH_SIZE', _env_int('DB_BATCH_SIZE', 100)),
    'streaming_save': True,   # jobs are written per-platform; _save() skips re-writing
    'env_prefix': 'KENYA',
    'check_url': os.getenv('KENYA_CHECK_URL', 'https://www.brightermonday.co.ke'),
}

PLATFORMS = {
    'brightermonday': {
        'name': 'BrighterMonday',
        'enabled': True,
        'parse_module': 'platforms.kenya.brightermonday',
        'url': 'https://www.brightermonday.co.ke/jobs',
        'wait_selector': 'div[data-cy="listing-cards-components"]',
        'wait_time': 10,
        'deep_scrape': True,
        'max_page_loads': 100,
        'pagination_url_pattern': 'https://www.brightermonday.co.ke/jobs?page={page}',
        # Featured/promoted cards are pinned at the top regardless of post date.
        # Raise the consecutive-old threshold so those old-dated featured cards
        # don't falsely trigger an early stop before reaching real recent listings.
        'stop_after_consecutive_old': 15,
        'selectors': {
            # Only card container + link are read at card level;
            # all other fields come from JSON-LD on the detail page.
            'job_cards': 'div[data-cy="listing-cards-components"]',
            'link': 'a[data-cy="listing-title-link"]',
        },
    },

    'careerjet': {
        'name': 'Careerjet',
        'enabled': True,
        'parse_module': 'platforms.kenya.careerjet',
        # {nw} is resolved at runtime from the cutoff gap (days since last scrape).
        # Careerjet supports: nw=1 (today), nw=7, nw=14, nw=30.
        'url': 'https://www.careerjet.co.ke/jobs?s=&l=Kenya&nw={nw}',
        'wait_selector': 'article.job',
        'wait_time': 10,
        'deep_scrape': True,
        'max_page_loads': 100,
        'pagination_url_pattern': 'https://www.careerjet.co.ke/jobs?s=&l=Kenya&nw={nw}&p={page}',
        'selectors': {
            # Only the card container selector is needed; all other fields are
            # extracted from JSON-LD on the detail page (deep scrape only).
            'job_cards': 'article.job',
        },
    },

    'fuzu': {
        'name': 'Fuzu',
        'enabled': True,
        'parse_module': 'platforms.kenya.fuzu',
        # {fp} is resolved at runtime to Fuzu's filters[published] value:
        #   today (≤1 day gap), week (≤7 days), month (≤30 days).
        'url': 'https://www.fuzu.com/kenya/job?filters[published]={fp}&filters[sort_by]=latest',
        'driver_type': 'uc',
        'wait_selector': 'a.b2c-card, section.job-list',
        'wait_time': 30,
        'deep_scrape': True,
        'max_page_loads': 100,
        'selectors': {
            # Only card container + link are read at card level;
            # all other fields come from JSON-LD on the detail page.
            'job_cards': 'a.b2c-card',
            'link': 'self',
        },
    },

    'jobwebkenya': {
        'name': 'JobWebKenya',
        'enabled': True,
        'parse_module': 'platforms.kenya.jobwebkenya',
        # {jw_time} is resolved at runtime to JobWebKenya's time= filter values:
        #   today (≤1 day gap), week (≤7 days), month (≤30 days).
        # The date archive URL is completely different from the generic /jobs/ listing.
        'url': 'https://jobwebkenya.com/date/?time={jw_time}&jobs_by_date=1',
        'wait_selector': 'li.job, div.job, article.job',
        'wait_time': 15,
        'deep_scrape': True,
        'max_page_loads': 100,
        'pagination_url_pattern': 'https://jobwebkenya.com/date/?time={jw_time}&jobs_by_date=1&paged={page}',
        'selectors': {
            # Only card container + link are read at card level;
            # all other fields come from JSON-LD on the detail page.
            'job_cards': 'li.job',
            'link': 'div#titlo strong a',
        },
    },

    'myjobmag': {
        'name': 'MyJobMag',
        'enabled': True,
        'parse_module': 'platforms.kenya.myjobmag',
        # {mjm_date} is resolved at runtime to MyJobMag's jobs-by-date path value:
        #   today (≤1 day gap), this-week (≤7 days), this-month (>7 days).
        'url': 'https://www.myjobmag.co.ke/jobs-by-date/{mjm_date}',
        'wait_selector': 'li.job-list-li, div.job-list, article.job',
        'wait_time': 15,
        'deep_scrape': True,
        'max_page_loads': 100,
        'pagination_url_pattern': 'https://www.myjobmag.co.ke/jobs-by-date/{mjm_date}/{page}',
        'selectors': {
            # Only card container + link are read at card level;
            # all other fields come from JSON-LD on the detail page.
            'job_cards': 'li.job-list-li',
            'link': 'h2 a',
        },
    },
}
