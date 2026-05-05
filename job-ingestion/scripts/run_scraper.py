import sys
import os
import time
import atexit
import signal
import asyncio
import logging
import threading
from datetime import datetime, timezone, timedelta
from typing import List, Dict, Set, Optional
from pathlib import Path
from concurrent.futures import ThreadPoolExecutor, as_completed

# Ensure project root is on sys.path regardless of working directory
_ROOT = Path(__file__).resolve().parent.parent
if str(_ROOT) not in sys.path:
    sys.path.insert(0, str(_ROOT))

from dotenv import load_dotenv
load_dotenv(_ROOT / ".env")

from core.logging_setup import configure_logging

from config.global_config import SELENIUM_CONFIG, ENABLED_COUNTRIES

from core.base import scrape, compute_fingerprint, is_non_job_posting
from core.storage import (
    save_jobs_mongo, save_jobs_mongo_sync, log_scrape, open_scrape_log, update_scrape_log,
    remove_expired_jobs, backfill_missing_fields,
    get_scrape_state, set_scrape_state,
)
from core.check_internet import check_internet

# ── Manual-stop flag ─────────────────────────────────────────────────────────
_manually_stopped = threading.Event()

def _handle_stop_signal(signum, frame):
    """Handle SIGINT / SIGTERM from the developer or scheduler.

    Writes 'stopped' status + partial stats to MongoDB immediately, then
    force-exits via os._exit() so we don't wait for Selenium threads to
    finish (they could block for minutes).  atexit is NOT used here because
    os._exit() skips it — we flush explicitly instead.
    """
    if _manually_stopped.is_set():
        return  # already handling, ignore duplicate signal
    _manually_stopped.set()
    log.info("Stop signal received — flushing log to MongoDB and exiting...")
    try:
        _cleanup_open_logs()   # writes status="stopped" + partial stats
    except Exception:
        pass
    import os as _os
    _os._exit(0)

signal.signal(signal.SIGINT,  _handle_stop_signal)
signal.signal(signal.SIGTERM, _handle_stop_signal)


# ── Thread-safe DB stats accumulator ─────────────────────────────────────────
class _AtomicStats:
    """Accumulates inserted/updated/matched counts from parallel DB writer threads."""
    def __init__(self):
        self._lock    = threading.Lock()
        self.inserted = 0
        self.updated  = 0
        self.matched  = 0
        self.scraped  = 0   # unique jobs collected (set separately)
        self.db_write_seconds = 0.0  # wall time inside save_jobs_mongo_sync (Zambia batches)
        self.db_batches = 0

    def add(self, result: Dict):
        with self._lock:
            self.inserted += result.get("inserted", 0)
            self.updated  += result.get("updated",  0)
            self.matched  += result.get("matched",  0)

    def add_db_time(self, seconds: float):
        with self._lock:
            self.db_write_seconds += seconds
            self.db_batches += 1

    def as_dict(self) -> Dict:
        with self._lock:
            return {
                "jobs_scraped": self.scraped,
                "inserted":     self.inserted,
                "updated":      self.updated,
                "matched":      self.matched,
            }


# ── atexit cleanup ────────────────────────────────────────────────────────────
# Runs when the process exits for any reason.
# - Manual stop (SIGINT/SIGTERM) → status = "stopped"
# - Crash / unexpected exit      → status = "failed"
_open_logs: List[Dict] = []   # {log_id, env_prefix, platform, stats: _AtomicStats}

def _cleanup_open_logs():
    is_manual = _manually_stopped.is_set()
    for entry in _open_logs:
        try:
            stats    = entry.get("stats")
            db_stats = stats.as_dict() if stats else {"jobs_scraped": 0, "inserted": 0, "updated": 0, "matched": 0}
            asyncio.run(log_scrape(
                entry["platform"],
                db_stats,
                entry["env_prefix"],
                success=False,
                error_message=(
                    "Manually stopped by developer"
                    if is_manual
                    else "Process exited unexpectedly before completion"
                ),
                log_id=entry["log_id"],
                status="stopped" if is_manual else "failed",
            ))
        except Exception:
            pass

atexit.register(_cleanup_open_logs)

log = logging.getLogger("run-scraper")


def _parse_cutoff(date_str: Optional[str]) -> Optional[datetime]:
    if not date_str:
        return None
    try:
        return datetime.strptime(str(date_str), "%Y-%m-%d").replace(tzinfo=timezone.utc)
    except (ValueError, TypeError):
        log.warning(f"Invalid cutoff_date '{date_str}' (expected YYYY-MM-DD). Scraping all jobs.")
        return None


class _BatchWriter:
    """Buffers jobs and writes to MongoDB in batches to reduce round-trips."""
    def __init__(self, platform: str, env_prefix: str, batch_size: int, db_stats: _AtomicStats):
        self.platform = platform
        self.env_prefix = env_prefix
        self.batch_size = batch_size
        self.db_stats = db_stats
        self._buffer: List[Dict] = []
        self._lock = threading.Lock()

    def add(self, job: Dict):
        with self._lock:
            self._buffer.append(job)
            if len(self._buffer) >= self.batch_size:
                self._flush_locked()

    def flush(self):
        with self._lock:
            self._flush_locked()

    def _flush_locked(self):
        if not self._buffer:
            return
        batch = self._buffer[:]
        self._buffer.clear()
        n = len(batch)
        t0 = time.perf_counter()
        # Release lock before DB call to avoid blocking scrape threads
        try:
            result = save_jobs_mongo_sync(batch, self.platform, self.env_prefix)
            self.db_stats.add(result)
            elapsed = time.perf_counter() - t0
            self.db_stats.add_db_time(elapsed)
            log.info(
                "  [MongoDB] bulk_write %d jobs in %.3fs (~%.0f jobs/s)",
                n, elapsed, n / elapsed if elapsed > 0 else 0.0,
            )
        except Exception as e:
            log.error(f"Batch save failed: {e}", exc_info=True)


def _compute_nw(cutoff_date) -> int:
    """Map the gap between today and cutoff_date to Careerjet's nw= filter values.

    Careerjet supports: nw=1 (today only), nw=7, nw=14, nw=30.
    We pick the smallest bucket that covers the full gap so no jobs are missed.
    """
    if not cutoff_date:
        return 7  # safe default when no cutoff is set
    from datetime import date as _date_cls
    gap = ((_date_cls.today()) - cutoff_date.date()).days
    if gap <= 1:
        return 1
    if gap <= 7:
        return 7
    if gap <= 14:
        return 14
    return 30


def _compute_fuzu_filter(cutoff_date) -> str:
    """Map the gap between today and cutoff_date to Fuzu's filters[published] values.

    Fuzu supports: today (last 24 h), week (last 7 days), month (last 30 days).
    We pick the smallest bucket that covers the full gap so no jobs are missed.
    """
    if not cutoff_date:
        return 'week'  # safe default when no cutoff is set
    from datetime import date as _date_cls
    gap = ((_date_cls.today()) - cutoff_date.date()).days
    if gap <= 1:
        return 'today'
    if gap <= 7:
        return 'week'
    return 'month'


def _compute_jobweb_filter(cutoff_date) -> str:
    """Map the gap between today and cutoff_date to JobWebKenya's time= filter values.

    JobWebKenya supports: today, week, month (via /date/?time=X&jobs_by_date=1).
    We pick the smallest bucket that covers the full gap so no jobs are missed.
    """
    if not cutoff_date:
        return 'week'  # safe default when no cutoff is set
    from datetime import date as _date_cls
    gap = ((_date_cls.today()) - cutoff_date.date()).days
    if gap <= 1:
        return 'today'
    if gap <= 7:
        return 'week'
    return 'month'


def _compute_myjobmag_filter(cutoff_date) -> str:
    """Map the gap between today and cutoff_date to MyJobMag's jobs-by-date path values.

    MyJobMag supports path-based date filters (confirmed from live site):
      today, yesterday, this-week, last-week, this-month, last-month.
    We pick the smallest bucket that fully covers the gap so no jobs are missed.
    """
    if not cutoff_date:
        return 'this-week'  # safe default when no cutoff is set
    from datetime import date as _date_cls
    gap = ((_date_cls.today()) - cutoff_date.date()).days
    if gap == 1:
        return 'today'
    if gap == 2:
        return 'yesterday'
    if gap >= 2 and gap <= 7:
        return 'this-week'
    if gap >= 7 and gap <= 14:
        return 'last-week'
    return 'this-month'


def _run_zambia(country_cfg: Dict, scraper_cfg: Dict,
                log_id: Optional[str] = None,
                db_stats: Optional[_AtomicStats] = None) -> List[Dict]:
    """Scrape GoZambiaJobs via a single /jobs listing URL with pagination (all jobs)."""
    from config.zambia_config import PLATFORMS
    from platforms.zambia.gozambiajobs import scrape_gozambia

    cutoff = _parse_cutoff(country_cfg.get('cutoff_date'))
    max_jobs_cfg = scraper_cfg.get('max_jobs_per_url', None)
    max_jobs: Optional[int]
    if max_jobs_cfg is None:
        max_jobs = None
    else:
        try:
            max_jobs = int(max_jobs_cfg)
        except (TypeError, ValueError):
            max_jobs = None
    deep_scrape = scraper_cfg.get('deep_scrape', True)
    batch_size = int(scraper_cfg.get('db_batch_size', 100)) or 100

    platform_config = PLATFORMS['gozambiajobs'].copy()
    platform_config['_key'] = 'gozambiajobs'
    platform_config['deep_scrape'] = deep_scrape
    base_url = platform_config['url']
    start_page = int(scraper_cfg.get('start_page', 1)) or 1
    platform_config['start_page'] = start_page

    all_jobs: List[Dict] = []
    seen_fps: Set[str] = set()
    env_prefix = scraper_cfg.get('env_prefix', '')
    if db_stats is None:
        db_stats = _AtomicStats()

    batch_writer = _BatchWriter('zambia', env_prefix, batch_size, db_stats)

    def enqueue_save(job: Dict):
        batch_writer.add(job)

    if cutoff:
        log.info(f"  [Zambia] Cutoff date: {cutoff.date()}")

    def scrape_url(url, label, category_slug=None):
        log.info(f"    {label}  ->  {url}")
        cfg = platform_config.copy()
        cfg['url'] = url
        # Preserve query params (e.g. filters[35173]=1&order=date) in pagination; add page={page}
        from urllib.parse import urlparse, parse_qs, urlencode
        base_path = url.split('?')[0] if '?' in url else url
        parsed = urlparse(url)
        params = parse_qs(parsed.query, keep_blank_values=True)
        params.pop('page', None)
        base_query = urlencode(params, doseq=True) if params else ''
        cfg['pagination_url_pattern'] = base_path + ('?' + base_query + '&' if base_query else '?') + 'page={page}'
        return scrape_gozambia(
            cfg,
            SELENIUM_CONFIG,
            max_jobs=max_jobs,
            known_fingerprints=None,
            cutoff_date=cutoff,
            active_category=category_slug,
            save_job_fn=enqueue_save,
        )

    def collect(jobs):
        n = 0
        for job in jobs:
            fp = compute_fingerprint(job)
            if fp not in seen_fps:
                seen_fps.add(fp)
                all_jobs.append(job)
                n += 1
        return n

    zambia_start = time.time()

    posted_filter = country_cfg.get('posted_filter')
    posted_filter_query = country_cfg.get('posted_filter_query')
    if posted_filter:
        log.info(
            f"  [Zambia] Posted filter: {posted_filter} → ?{posted_filter_query} (server-side date filter)"
        )

    # Single URL: /jobs with pagination — "All Jobs" (same coverage as multi-pass, fewer page loads).
    initial_url = base_url
    if posted_filter_query:
        initial_url = base_url + ('&' if '?' in base_url else '?') + posted_filter_query
    if start_page >= 2:
        initial_url = initial_url + ('&' if '?' in initial_url else '?') + f'page={start_page}'
        log.info(f"  Quick test: starting on page {start_page} (ZAMBIA_START_PAGE)")
    log.info("  [Zambia] Scraping: GoZambiaJobs /jobs")
    pass_start = time.time()
    jobs = scrape_url(initial_url, "All Jobs", None)
    new = collect(jobs)
    pass_elapsed = time.time() - pass_start
    log.info(
        f"    All Jobs: +{new} new (total: {len(all_jobs)}) — scrape took {pass_elapsed:.0f}s"
    )
    batch_writer.flush()
    db_stats.scraped = len(all_jobs)
    if log_id:
        asyncio.run(update_scrape_log(
            log_id, env_prefix, "main",
            len(all_jobs), live_stats=db_stats.as_dict(),
        ))

    zambia_elapsed = time.time() - zambia_start
    scrape_time = pass_elapsed
    db_s = db_stats.db_write_seconds
    db_n = db_stats.db_batches
    other = max(0.0, scrape_time - db_s)
    log.info(
        f"  [Zambia] Done — {len(all_jobs)} jobs in {zambia_elapsed:.0f}s "
        f"(scrape {other:.0f}s | db {db_s:.1f}s)"
    )
    return all_jobs, db_stats


def _run_kenya(country_cfg: Dict, scraper_cfg: Dict,
               log_id: Optional[str] = None,
               db_stats: Optional[_AtomicStats] = None) -> List[Dict]:
    import importlib
    from config.kenya_config import PLATFORMS

    cutoff      = _parse_cutoff(country_cfg.get('cutoff_date'))
    max_jobs    = scraper_cfg.get('max_jobs_per_platform', 99999)
    deep_scrape = scraper_cfg.get('deep_scrape', True)
    env_prefix  = scraper_cfg.get('env_prefix', '')
    max_workers = int(scraper_cfg.get('threads', 3)) or 1

    platforms_to_scrape = {
        k: v for k, v in PLATFORMS.items()
        if v.get('enabled', True)
    }

    if cutoff:
        log.info(f"  [Kenya] Cutoff date: {cutoff.date()}")
    disabled = [k for k, v in PLATFORMS.items() if not v.get('enabled', True)]
    if disabled:
        log.info(f"  [Kenya] Disabled: {', '.join(disabled)}")
    log.info(
        f"  [Kenya] Scraping {len(platforms_to_scrape)} platforms "
        f"with {max_workers} parallel thread(s): {', '.join(platforms_to_scrape)}"
    )

    all_jobs:      List[Dict]    = []
    all_jobs_lock: threading.Lock = threading.Lock()
    if db_stats is None:
        db_stats = _AtomicStats()

    batch_size = int(scraper_cfg.get('db_batch_size', 100)) or 100

    def scrape_platform(platform_key: str, platform_cfg: Dict) -> tuple:
        """Worker: scrape one Kenya platform, return (platform_key, jobs).

        parse_fn is resolved dynamically from platform_cfg['parse_module'] so
        adding a new platform only requires a new entry in kenya_config.PLATFORMS
        — no changes to this file are needed.
        """
        parse_module_path = platform_cfg.get('parse_module')
        if not parse_module_path:
            log.warning("  [Kenya] '%s' has no 'parse_module' in PLATFORMS config — skipping", platform_key)
            return platform_key, []
        try:
            mod = importlib.import_module(parse_module_path)
            parse_fn = getattr(mod, 'parse_job_card')
        except (ImportError, AttributeError) as e:
            log.warning("  [Kenya] Could not load parse function for '%s': %s", platform_key, e)
            return platform_key, []

        log.info(f"\n{'='*60}\n  KENYA -- {platform_cfg['name'].upper()}\n{'='*60}\n")
        cfg = platform_cfg.copy()
        cfg['_key']        = platform_key
        cfg['deep_scrape'] = deep_scrape

        # Resolve URL date-filter placeholders before scrape() is called so that
        # pagination_url_pattern.format(page=...) still works correctly afterwards.
        #   {nw}       → Careerjet   nw= values        (1 | 7 | 14 | 30)
        #   {fp}       → Fuzu        filters[published]  (today | week | month)
        #   {jw_time}  → JobWebKenya time= values        (today | week | month)
        #   {mjm_date} → MyJobMag    jobs-by-date/ path  (today | this-week | this-month)
        url_raw = cfg.get('url', '')
        pag_raw = cfg.get('pagination_url_pattern', '')
        if '{nw}' in url_raw or '{nw}' in pag_raw:
            nw = _compute_nw(cutoff)
            cfg['url'] = url_raw.replace('{nw}', str(nw))
            if pag_raw:
                cfg['pagination_url_pattern'] = pag_raw.replace('{nw}', str(nw))
            log.info("  [Kenya/%s] Date filter: nw=%d (cutoff: %s)",
                     platform_key, nw, cutoff.date() if cutoff else 'none')
        if '{fp}' in url_raw or '{fp}' in pag_raw:
            fp = _compute_fuzu_filter(cutoff)
            cfg['url'] = cfg.get('url', url_raw).replace('{fp}', fp)
            if cfg.get('pagination_url_pattern', pag_raw):
                cfg['pagination_url_pattern'] = cfg.get('pagination_url_pattern', pag_raw).replace('{fp}', fp)
            log.info("  [Kenya/%s] Date filter: filters[published]=%s (cutoff: %s)",
                     platform_key, fp, cutoff.date() if cutoff else 'none')
        if '{jw_time}' in url_raw or '{jw_time}' in pag_raw:
            jw = _compute_jobweb_filter(cutoff)
            cfg['url'] = cfg.get('url', url_raw).replace('{jw_time}', jw)
            if cfg.get('pagination_url_parameter', pag_raw):
                cfg['pagination_url_pattern'] = cfg.get('pagination_url_pattern', pag_raw).replace('{jw_time}', jw)
            log.info("  [Kenya/%s] Date filter: time=%s (cutoff: %s)",
                     platform_key, jw, cutoff.date() if cutoff else 'none')
        if '{mjm_date}' in url_raw or '{mjm_date}' in pag_raw:
            mjm = _compute_myjobmag_filter(cutoff)
            cfg['url'] = cfg.get('url', url_raw).replace('{mjm_date}', mjm)
            if cfg.get('pagination_url_pattern', pag_raw):
                cfg['pagination_url_pattern'] = cfg.get('pagination_url_pattern', pag_raw).replace('{mjm_date}', mjm)
            log.info("  [Kenya/%s] Date filter: jobs-by-date/%s (cutoff: %s)",
                     platform_key, mjm, cutoff.date() if cutoff else 'none')

        # Fuzu-specific extra hooks — loaded from its own module so this
        # runner stays generic; any platform can expose these functions.
        extra_kwargs: Dict = {}
        if hasattr(mod, 'fuzu_wait_for_jobs'):
            extra_kwargs['wait_for_jobs_fn'] = lambda d: mod.fuzu_wait_for_jobs(d, cfg)
        if hasattr(mod, 'fuzu_try_load_more'):
            extra_kwargs['try_load_more_fn'] = mod.fuzu_try_load_more
        if hasattr(mod, 'fuzu_trigger_lazy'):
            extra_kwargs['trigger_lazy_fn']  = mod.fuzu_trigger_lazy

        # Create a batch writer before scraping starts so every job is written
        # to MongoDB as soon as it is parsed — no waiting for all pages to finish.
        writer = _BatchWriter(platform_key, env_prefix, batch_size, db_stats)
        collected: List[Dict] = []

        consecutive_old_limit = cfg.get('stop_after_consecutive_old', 5)

        def _on_job(job: Dict):
            """Called by scrape() for each job the moment it is parsed."""
            job.pop('is_featured', None)   # internal flag — not stored in MongoDB
            if is_non_job_posting(job.get('title', '')):
                log.debug("  [Kenya/%s] Skipping non-job posting: %s", platform_key, job.get('title'))
                return
            collected.append(job)
            writer.add(job)   # buffers; flushes every batch_size jobs automatically

        jobs = scrape(
            parse_fn, cfg, SELENIUM_CONFIG,
            max_jobs=max_jobs, cutoff_date=cutoff,
            stop_after_consecutive_old=consecutive_old_limit,
            save_job_fn=_on_job,
            **extra_kwargs,
        )
        writer.flush()   # flush any remainder after the last page

        return platform_key, collected

    with ThreadPoolExecutor(max_workers=max_workers) as executor:
        future_to_key = {
            executor.submit(scrape_platform, pk, pcfg): pk
            for pk, pcfg in platforms_to_scrape.items()
        }

        for fut in as_completed(future_to_key):
            platform_key = future_to_key[fut]
            platform_name = platforms_to_scrape[platform_key]['name']
            try:
                pk, jobs = fut.result()
                if jobs:
                    with all_jobs_lock:
                        all_jobs.extend(jobs)
                    log.info(f"  [Kenya] {platform_name}: {len(jobs)} jobs scraped "
                             f"(total so far: {len(all_jobs)})")
                else:
                    log.warning(f"  [Kenya] {platform_name}: 0 jobs scraped")
            except Exception as e:
                log.error(f"  [Kenya] {platform_name} FAILED: {e}", exc_info=True)

            # Push live progress to MongoDB after each platform finishes
            if log_id:
                with all_jobs_lock:
                    current_total = len(all_jobs)
                db_stats.scraped = current_total
                asyncio.run(update_scrape_log(
                    log_id, env_prefix, platform_key,
                    current_total, live_stats=db_stats.as_dict(),
                ))
                s = db_stats.as_dict()
                log.info(
                    f"  [Kenya] Log updated → {platform_key}: "
                    f"{s['jobs_scraped']} scraped | "
                    f"{s['inserted']} inserted | {s['updated']} updated | {s['matched']} matched"
                )

    db_stats.scraped = len(all_jobs)
    log.info(f"  [Kenya] Done — {len(all_jobs)} total jobs")
    return all_jobs, db_stats


async def _save(
    jobs: List[Dict],
    platform_label: str,
    scraper_cfg: Dict,
    cutoff_date: Optional[datetime] = None,
    log_id: Optional[str] = None,
    db_stats: Optional[_AtomicStats] = None,
):
    env_prefix = scraper_cfg.get('env_prefix', '')

    if scraper_cfg.get('streaming_save'):
        # Jobs were already written by the streaming writer threads.
        # Use the accumulated real DB stats if available.
        final_stats = db_stats.as_dict() if db_stats else {
            "jobs_scraped": len(jobs), "inserted": len(jobs), "updated": 0, "matched": 0
        }
        log.info(f"  [{platform_label}] Streaming save complete → {final_stats}")
        await log_scrape(platform_label, final_stats, env_prefix, success=True, log_id=log_id)
        return

    if not jobs:
        log.info(f"  No jobs to save for {platform_label}.")
        await log_scrape(
            platform_label,
            {"jobs_scraped": 0, "inserted": 0, "updated": 0, "matched": 0},
            env_prefix, success=True, log_id=log_id,
        )
        return

    stats = await save_jobs_mongo(jobs, platform_label, env_prefix)
    stats.setdefault("jobs_scraped", len(jobs))
    log.info(f"  [{platform_label}] Storage result: {stats}")
    await log_scrape(platform_label, stats, env_prefix, success=True, log_id=log_id)


COUNTRY_RUNNERS = {
    'zambia': _run_zambia,
    'kenya': _run_kenya,
}


def _load_country_configs() -> List[tuple]:
    """Auto-load country configs from COUNTRY_REGISTRY filtered by TARGET_COUNTRY.

    Each registered country must have a `config/{country}_config.py` that
    exports COUNTRY_CONFIG and SCRAPER_CONFIG.  Adding a new country only
    requires: (1) creating that file, (2) adding its key to COUNTRY_REGISTRY.
    """
    import importlib
    from config.global_config import COUNTRY_REGISTRY

    target = (os.getenv("TARGET_COUNTRY") or "").strip().lower()
    if target and target not in COUNTRY_REGISTRY:
        log.warning(
            "Invalid TARGET_COUNTRY=%r — must be one of %s. Loading all countries.",
            target, list(COUNTRY_REGISTRY),
        )
        target = ""

    configs = []
    for country in COUNTRY_REGISTRY:
        if target and country != target:
            continue
        try:
            mod = importlib.import_module(f"config.{country}_config")
            configs.append((country, mod.COUNTRY_CONFIG, mod.SCRAPER_CONFIG))
        except ImportError as e:
            log.warning("Could not load config for '%s': %s", country, e)
    return configs


def _resolve_incremental_cutoff(
    country_key: str,
    country_name: str,
    env_prefix: str,
    config_cutoff: Optional[str],
) -> Optional[str]:
    """Return the cutoff date string (YYYY-MM-DD) to use for this run.

    Priority:
      1. Explicit env override (e.g. ZAMBIA_CUTOFF_DATE set by the operator)
         → use as-is; useful for manual back-fills.
      2. MongoDB scrape_state from the last successful run
         → subtract 1 day as overlap buffer to catch late-indexed jobs.
      3. Config default (computed from ZAMBIA_CUTOFF_DAYS or KENYA_CUTOFF_DATE)
         → first-ever run bootstrap.

    Only (1) is checked via env so that the ZAMBIA_CUTOFF_DAYS dynamic
    default does not shadow the state-based cutoff.
    """
    # ── 1. Explicit env override ──────────────────────────────────────────────
    env_key = f"{env_prefix}_CUTOFF_DATE" if env_prefix else "CUTOFF_DATE"
    env_override = (os.getenv(env_key) or "").strip()
    if env_override:
        log.info(
            "  [%s] Cutoff: env override (%s=%s) — state-based logic bypassed",
            country_name, env_key, env_override,
        )
        return env_override

    # ── 2. MongoDB state from last successful run ─────────────────────────────
    try:
        state = asyncio.run(get_scrape_state(country_key, env_prefix))
    except Exception as e:
        log.warning("  [%s] Could not read scrape state: %s", country_name, e)
        state = {}

    if state.get("last_cutoff_date"):
        last = state["last_cutoff_date"]
        # 1-day overlap: re-scrape yesterday to catch jobs that were posted
        # just before midnight but only indexed by the site the next morning.
        overlap_cutoff = (
            datetime.fromisoformat(last) - timedelta(days=1)
        ).strftime("%Y-%m-%d")
        log.info(
            "  [%s] Cutoff: incremental — last run used %s → this run uses %s (−1 day overlap)",
            country_name, last, overlap_cutoff,
        )
        return overlap_cutoff

    # ── 3. Bootstrap default from config ─────────────────────────────────────
    log.info(
        "  [%s] Cutoff: no previous state — bootstrap from config: %s",
        country_name, config_cutoff,
    )
    return config_cutoff


def _run_country_full(country_key: str, cfg: Dict, scraper_cfg: Dict):
    """Run the complete pipeline for one country — open log, scrape, save, close log.

    Designed to be called from a ThreadPoolExecutor so Zambia and Kenya
    can run fully in parallel.

    Incremental logic
    -----------------
    Before scraping: resolve a dynamic cutoff date (env override → MongoDB state
    → config default).  After a *successful* run: persist today's date as the new
    state so the next run automatically starts from there.  Failed runs do NOT
    update state — the next run retries the same window automatically.
    """
    country_name = cfg.get('country_name', country_key)
    env_prefix   = scraper_cfg.get('env_prefix', '')
    runner       = COUNTRY_RUNNERS.get(country_key)

    if not runner:
        log.warning(f"No runner registered for '{country_key}', skipping.")
        return

    # ── Resolve cutoff (incremental) ─────────────────────────────────────────
    dynamic_cutoff = _resolve_incremental_cutoff(
        country_key, country_name, env_prefix, cfg.get('cutoff_date')
    )
    # Inject dynamic cutoff into a copy of cfg so the runner sees the right date
    cfg = {**cfg, 'cutoff_date': dynamic_cutoff}

    # ── Country-specific post-cutoff hook (e.g. widen server-side URL filter) ─
    # Each country config may expose align_filter_fn(cfg, dynamic_cutoff) → cfg
    # in its SCRAPER_CONFIG.  This keeps country-specific logic out of this
    # generic orchestrator — adding a new country never requires editing here.
    align_fn = scraper_cfg.get('align_filter_fn')
    if align_fn and dynamic_cutoff:
        updated_cfg = align_fn(cfg, dynamic_cutoff)
        if updated_cfg.get('posted_filter') != cfg.get('posted_filter'):
            log.info(
                "  [%s] Server-side filter widened: '%s' → '%s' to cover the cutoff gap",
                country_name,
                cfg.get('posted_filter', 'today'),
                updated_cfg.get('posted_filter'),
            )
        cfg = updated_cfg

    log.info(f"  [{country_name}] Starting scrape...")

    log_id = asyncio.run(open_scrape_log(country_key, env_prefix))
    log.debug(f"  [{country_name}] Scrape log opened (id={log_id})")

    db_stats  = _AtomicStats()
    log_entry: Dict = {"log_id": log_id, "env_prefix": env_prefix,
                       "platform": country_key, "stats": db_stats}
    _open_logs.append(log_entry)

    success = False
    jobs: List[Dict] = []
    try:
        cutoff = _parse_cutoff(dynamic_cutoff)
        result = runner(cfg, scraper_cfg, log_id=log_id, db_stats=db_stats)

        jobs = result[0] if isinstance(result, tuple) else result

        asyncio.run(_save(jobs, country_key, scraper_cfg,
                          cutoff_date=cutoff, log_id=log_id, db_stats=db_stats))
        _open_logs[:] = [e for e in _open_logs if e["log_id"] != log_id]
        success = True

    except KeyboardInterrupt:
        db_s = db_stats.as_dict()
        asyncio.run(log_scrape(country_key, db_s, env_prefix, success=False,
                               error_message="Manually stopped by developer",
                               status="stopped", log_id=log_id))
        _open_logs[:] = [e for e in _open_logs if e["log_id"] != log_id]
        raise
    except Exception as e:
        log.error(f"{country_name} scrape failed: {e}", exc_info=True)
        db_s = db_stats.as_dict()
        asyncio.run(log_scrape(country_key, db_s, env_prefix, success=False,
                               error_message=str(e), status="failed", log_id=log_id))
        _open_logs[:] = [e for e in _open_logs if e["log_id"] != log_id]
    finally:
        # ── Persist state only on success ─────────────────────────────────────
        # Failed / interrupted runs leave state unchanged so the next run
        # retries the same window automatically — no jobs are silently skipped.
        if success:
            today = datetime.now(timezone.utc).strftime("%Y-%m-%d")
            try:
                asyncio.run(set_scrape_state(
                    country_key, today, env_prefix,
                    jobs_collected=len(jobs),
                ))
            except Exception as e:
                log.warning("  [%s] Could not persist scrape state: %s", country_name, e)


def run_once():
    configure_logging()
    start   = datetime.now()
    configs = _load_country_configs()

    # Filter to enabled countries only and verify connectivity
    active: List[tuple] = []
    for country_key, cfg, scraper_cfg in configs:
        if not ENABLED_COUNTRIES.get(country_key, False):
            log.info(
                "[%s] Not targeted by TARGET_COUNTRY — skipping",
                cfg.get("country_name", country_key),
            )
            continue
        check_url = scraper_cfg.get('check_url', 'https://www.google.com')
        if not check_internet(check_url):
            log.error(f"[{cfg.get('country_name', country_key)}] Cannot reach {check_url} — skipping")
            continue
        active.append((country_key, cfg, scraper_cfg))

    if not active:
        log.warning("No active countries to scrape.")
        return

    log.info(f"Running {len(active)} country scraper(s) in parallel: "
             f"{', '.join(ck.upper() for ck, _, _ in active)}")

    # ── Run all countries simultaneously ────────────────────────────────────
    with ThreadPoolExecutor(max_workers=len(active)) as country_pool:
        futures = {
            country_pool.submit(_run_country_full, ck, cfg, sc): ck
            for ck, cfg, sc in active
        }
        for fut in as_completed(futures):
            ck = futures[fut]
            try:
                fut.result()
            except Exception as e:
                log.error(f"Country runner '{ck}' raised an uncaught exception: {e}",
                          exc_info=True)

    log.info("\n-- Post-scrape maintenance --")
    maintenance_start = time.time()
    for country_key, cfg, scraper_cfg in configs:
        if not ENABLED_COUNTRIES.get(country_key, False):
            continue
        env_prefix   = scraper_cfg.get('env_prefix', '')
        country_name = cfg.get('country_name', country_key)

        # 1. Back-fill requirements / education / experience from stored descriptions
        try:
            bf_start = time.time()
            bf_stats = asyncio.run(backfill_missing_fields(env_prefix, batch_limit=1000))
            log.info(f"  [{country_name}] Back-fill missing fields: {bf_stats} ({time.time() - bf_start:.0f}s)")
        except Exception as e:
            log.error(f"  [{country_name}] Back-fill failed: {e}", exc_info=True)

        # 2. Soft-delete expired jobs (is_active=False) and reactivate still-open ones
        try:
            exp_start = time.time()
            exp_stats = asyncio.run(remove_expired_jobs(env_prefix))
            log.info(f"  [{country_name}] is_active maintenance: {exp_stats} ({time.time() - exp_start:.0f}s)")
        except Exception as e:
            log.error(f"  [{country_name}] is_active maintenance failed: {e}", exc_info=True)

    elapsed = (datetime.now() - start).total_seconds()
    maintenance_elapsed = time.time() - maintenance_start
    log.info(
        f"All done in {elapsed:.0f}s "
        f"(scrape {elapsed - maintenance_elapsed:.0f}s | maintenance {maintenance_elapsed:.0f}s)"
    )


if __name__ == "__main__":
    try:
        run_once()
        sys.exit(0)
    except KeyboardInterrupt:
        log.info("\nScraper interrupted by user. Shutting down gracefully.")
        sys.exit(130)
