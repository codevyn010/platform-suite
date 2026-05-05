"""Zambia config. Override via env: ZAMBIA_CUTOFF_DATE, ZAMBIA_CUTOFF_DAYS, ZAMBIA_MAX_JOBS_PER_URL, etc."""
import os
from datetime import datetime, timezone, timedelta

from config.global_config import SCRAPER_CONFIG_BASE


def _env_int(key: str, default: int) -> int:
    try:
        return int(os.getenv(key, str(default)))
    except (TypeError, ValueError):
        return default


def _env_int_or_none(key: str, default: int | None = None) -> int | None:
    """Return None (no job-count cap) when env unset, empty, '0', 'none', 'unlimited'. Else return int."""
    v = os.getenv(key)
    if v is None:
        return default
    v = str(v).strip().lower()
    if not v or v in ('0', 'none', 'unlimited', 'inf', 'all'):
        return None
    try:
        return int(v)
    except (TypeError, ValueError):
        return default


def _env_str(key: str, default: str | None) -> str | None:
    """Safe string: returns default if env unset or empty."""
    v = os.getenv(key)
    return v.strip() if v and v.strip() else default


def _zambia_cutoff_days_int() -> int | None:
    """Days back from today (UTC) for the minimum posted_date.

    - **Default when unset: 1** — cutoff = yesterday; fits daily GCP / Cloud Scheduler runs.
    - Set ``ZAMBIA_CUTOFF_DAYS=0`` for cutoff = start of today (stricter).
    - Set ``ZAMBIA_CUTOFF_DAYS=none`` or ``all`` to disable days-based cutoff (fall back to
      ``ZAMBIA_CUTOFF_DATE`` or full listing).
    """
    v = os.getenv("ZAMBIA_CUTOFF_DAYS")
    if v is None:
        return 1
    s = str(v).strip().lower()
    if s in ("", "none", "off", "all", "unlimited"):
        return None
    try:
        n = int(s)
        return n if n >= 0 else None
    except (TypeError, ValueError):
        return 1


def _resolve_cutoff_date() -> str | None:
    """Resolve cutoff date: ZAMBIA_CUTOFF_DAYS takes precedence over ZAMBIA_CUTOFF_DATE.
    - ZAMBIA_CUTOFF_DAYS=N (default **1**): cutoff = (today UTC − N days). Use ``none`` to disable.
    - ZAMBIA_CUTOFF_DATE=YYYY-MM-DD: fixed date (only if days-based cutoff is off).
    - When ZAMBIA_POSTED_FILTER is set but no cutoff: derive from posted filter (site filter is unreliable).
    - Neither: default None (scrape all).
    """
    n_days = _zambia_cutoff_days_int()
    if n_days is not None:
        return (datetime.now(timezone.utc).date() - timedelta(days=n_days)).isoformat()
    explicit = _env_str('ZAMBIA_CUTOFF_DATE', None)
    if explicit:
        return explicit
    # Site's ?posted= filter is not strict (page 13 still shows "3w ago"). Derive cutoff from posted_filter.
    pf = _resolve_posted_filter()
    if pf and pf != 'any-time':
        days_map = {'today': 0, 'last-3-days': 3, 'last-7-days': 7, 'last-14-days': 14, 'last-30-days': 30}
        n = days_map.get(pf, 30)
        return (datetime.now(timezone.utc).date() - timedelta(days=n)).isoformat()
    return None


# GoZambiaJobs real filter IDs (from ?filters[35173]=N in the site's own filter URLs).
# ?posted=today is silently ignored by the site — these are the correct server-side params.
# order=date ensures newest-first so our cutoff-based early-stop works correctly.
_POSTED_OPTIONS = ('any-time', 'today', 'last-3-days', 'last-7-days', 'last-14-days', 'last-30-days')
_POSTED_FILTER_QUERY: dict[str, str] = {
    'today':        'filters%5B35173%5D=1&order=date',
    'last-3-days':  'filters%5B35173%5D=3&order=date',
    'last-7-days':  'filters%5B35173%5D=7&order=date',
    'last-14-days': 'filters%5B35173%5D=14&order=date',
    'last-30-days': 'filters%5B35173%5D=30&order=date',
}


def get_posted_filter_query(filter_name: str | None) -> str | None:
    """Return the correct GoZambiaJobs URL query string for the given posted-at filter name."""
    if not filter_name or filter_name == 'any-time':
        return 'order=date'
    return _POSTED_FILTER_QUERY.get(filter_name)


def _days_to_filter(n: int) -> str:
    """Map a number of days to the closest GoZambiaJobs posted-at filter name."""
    if n <= 1:  return 'today'
    if n <= 3:  return 'last-3-days'
    if n <= 7:  return 'last-7-days'
    if n <= 14: return 'last-14-days'
    return 'last-30-days'   # site maximum


def _resolve_posted_filter() -> str | None:
    """Resolve the initial GoZambiaJobs 'Posted At' filter from env config.

    Called once at module load to populate COUNTRY_CONFIG.
    ZAMBIA_POSTED_FILTER env var takes precedence; falls back to ZAMBIA_CUTOFF_DAYS.
    Returns a filter name like 'last-3-days', or None (no filter).
    """
    explicit = _env_str('ZAMBIA_POSTED_FILTER', None)
    if explicit:
        v = str(explicit).strip().lower().replace(' ', '-')
        if v in _POSTED_OPTIONS:
            return v
        if v in ('0', 'none', ''):
            return None
    n = _zambia_cutoff_days_int()
    if n is not None:
        return _days_to_filter(n)
    return None


_resolved_posted_filter = _resolve_posted_filter()
COUNTRY_CONFIG = {
    'country_name': 'Zambia',
    'cutoff_date': _resolve_cutoff_date(),
    'posted_filter': _resolved_posted_filter,
    # Correct server-side filter query for GoZambiaJobs (replaces the broken ?posted= param).
    'posted_filter_query': get_posted_filter_query(_resolved_posted_filter),
}


def align_filter_to_cutoff(cfg: dict, dynamic_cutoff: str) -> dict:
    """Widen the GoZambiaJobs server-side filter to cover the actual cutoff gap.

    Called at scrape time (after the incremental cutoff is resolved from MongoDB
    state).  Unlike _resolve_posted_filter — which reads env config at startup —
    this computes the real gap since the last successful run and widens the
    filter if needed (e.g. after a crashed or skipped run).
    Registered as SCRAPER_CONFIG['align_filter_fn'] for generic orchestration.
    """
    from datetime import datetime, timezone
    try:
        gap_days = (datetime.now(timezone.utc).date() - datetime.fromisoformat(dynamic_cutoff).date()).days
        aligned  = _days_to_filter(gap_days)
        return {**cfg, 'posted_filter': aligned, 'posted_filter_query': get_posted_filter_query(aligned)}
    except (ValueError, TypeError):
        return cfg

def _env_bool(key: str, default: bool) -> bool:
    v = os.getenv(key)
    if v is None:
        return default
    return str(v).strip().lower() in ('1', 'true', 'yes', 'on')


SCRAPER_CONFIG = {
    **SCRAPER_CONFIG_BASE,
    'max_jobs_per_url': _env_int_or_none('ZAMBIA_MAX_JOBS_PER_URL'),  # None = no cap (pagination + cutoff only)
    'deep_scrape': _env_bool('ZAMBIA_DEEP_SCRAPE', SCRAPER_CONFIG_BASE['deep_scrape']),
    'start_page': max(1, _env_int('ZAMBIA_START_PAGE', 1)),  # Start on page N (e.g. 2 to skip page 1)
    'db_batch_size': _env_int('ZAMBIA_DB_BATCH_SIZE', _env_int('DB_BATCH_SIZE', 100)),
    'streaming_save': True,
    'env_prefix': 'ZAMBIA',
    'check_url': os.getenv('ZAMBIA_CHECK_URL', 'https://gozambiajobs.com'),
    # Hook called by run_scraper after resolving the incremental cutoff.
    # Widens the server-side URL filter to cover the full gap since last run.
    # Set to None in a country config to skip this step.
    'align_filter_fn': align_filter_to_cutoff,
}

PLATFORMS = {
    'gozambiajobs': {
        'name': 'GoZambiaJobs',
        'enabled': True,
        'url': 'https://gozambiajobs.com/jobs',
        'wait_selector': 'div[class*="job-listings-item"]',
        'wait_time': 8,
        'deep_scrape': True,
        'max_page_loads': None,        # controlled by cutoff_date + max_jobs_per_url
        'pagination_url_pattern': 'https://gozambiajobs.com/jobs?page={page}',
        'skip_try_load_more': True,    # /jobs = page 1, ?page=2 = page 2. Don't click links.
        'country': 'Zambia',
        'currency': 'ZMW',
        'selectors': {
            'job_cards': 'div[class*="job-listings-item"]',
            'title': 'h3',
            'company': 'a[href*="/companies/"]',
            'location': 'a[href*="/jobs/in-"]',
            'employment_type': (
                'a[href*="/jobs/full-time"], a[href*="/jobs/part-time"], '
                'a[href*="/jobs/contract"], a[href*="/jobs/internship"], '
                'a[href*="/jobs/temporary"], a[href*="/jobs/consultancy"]'
            ),
            'link': 'a:has(h3)',
            'apply_link': 'a[href*="/apply"]',
        },
    },
}