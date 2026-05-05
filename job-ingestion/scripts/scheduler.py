import sys
import signal
import time
import logging
import subprocess
import threading
from datetime import datetime, timedelta
from pathlib import Path

# Ensure project root is on sys.path regardless of working directory
_ROOT = Path(__file__).resolve().parent.parent
if str(_ROOT) not in sys.path:
    sys.path.insert(0, str(_ROOT))

from dotenv import load_dotenv
load_dotenv(_ROOT / ".env")

from core.logging_setup import configure_logging
configure_logging()

from config.global_config import ENABLED_COUNTRIES, SCHEDULER_CONFIG

SCRAPER_SCRIPT = Path(__file__).parent / "run_scraper.py"

RETRY_BACKOFF_MINUTES    = SCHEDULER_CONFIG['retry_backoff_minutes']
MAX_CONSECUTIVE_FAILURES = SCHEDULER_CONFIG['max_consecutive_failures']

# If the scraper runs beyond this limit it is considered stuck in an
# infinite loop — it will be killed and its MongoDB log marked "stopped".
MAX_SCRAPE_RUNTIME_HOURS = SCHEDULER_CONFIG['max_scrape_runtime_hours']

log = logging.getLogger("scheduler")

_shutdown = threading.Event()


def _mark_inprogress_logs(reason: str, status: str = "failed"):
    """Update any in_progress scrape logs in MongoDB.

    status values:
      "failed"  — unexpected crash / error
      "stopped" — deliberately terminated (loop-detection or manual kill)

    Called by the scheduler when it force-kills a stuck scraper, because
    SIGKILL prevents the child's atexit handler from running.
    """
    try:
        import asyncio
        import os
        from datetime import datetime, timezone
        from motor.motor_asyncio import AsyncIOMotorClient
        import certifi

        async def _do():
            pairs = [
                ("ZAMBIA_DATABASE_NAME",),
                ("KENYA_DATABASE_NAME",),
            ]
            for (db_key,) in pairs:
                uri = os.getenv("MONGODB_URI")
                db  = os.getenv(db_key)
                if not uri or not db:
                    continue
                client = AsyncIOMotorClient(uri, tlsCAFile=certifi.where())
                logs = client[db]["scraping-logs"]
                result = await logs.update_many(
                    {"status": "in_progress"},
                    {"$set": {
                        "status":        status,
                        "success":       False,
                        "completed_at":  datetime.now(timezone.utc),
                        "error_message": reason,
                    }},
                )
                if result.modified_count:
                    log.info("Marked %d in-progress log(s) as '%s' (%s)",
                             result.modified_count, status, db)
                client.close()

        asyncio.run(_do())
    except Exception as e:
        log.warning("Could not update scrape logs in MongoDB: %s", e)


def _get_interval_minutes() -> int:
    """Returns the smallest schedule_interval_minutes across all enabled country configs."""
    default_interval = SCHEDULER_CONFIG['default_interval_minutes']
    intervals = []
    try:
        from config.zambia_config import SCRAPER_CONFIG as zs
        if ENABLED_COUNTRIES.get('zambia', False):
            intervals.append(zs.get('schedule_interval_minutes', default_interval))
    except ImportError:
        pass
    try:
        from config.kenya_config import SCRAPER_CONFIG as ks
        if ENABLED_COUNTRIES.get('kenya', False):
            intervals.append(ks.get('schedule_interval_minutes', default_interval))
    except ImportError:
        pass
    return min(intervals) if intervals else default_interval


def run_scraper(interval_secs: float) -> tuple:
    """Launch the scraper and let it run to completion — with two exceptions:

    1. Normal overrun  (elapsed > interval but ≤ MAX_SCRAPE_RUNTIME_HOURS):
       Scraper keeps running. A log message notes the overrun. Next run starts
       immediately after it finishes. Log is NOT marked failed.

    2. Stuck-in-loop   (elapsed > MAX_SCRAPE_RUNTIME_HOURS):
       Scraper is killed, its MongoDB log is marked 'failed', and the
       scheduler restarts it right away.

    Returns (ok: bool, elapsed_secs: float).
    """
    max_runtime_secs = MAX_SCRAPE_RUNTIME_HOURS * 3600

    log.info(
        "Starting scrape — interval: %.0f min | loop-detection limit: %dh",
        interval_secs / 60, MAX_SCRAPE_RUNTIME_HOURS,
    )

    run_start = time.monotonic()

    try:
        log.info("=" * 60)
        log.info(
            "Scrape subprocess started at %s",
            datetime.now().strftime("%Y-%m-%d %H:%M:%S"),
        )
        log.info("=" * 60)

        # Inherit stdout/stderr so scraper logs go to the same terminal (or Cloud Logging).
        proc = subprocess.Popen(
            [sys.executable, str(SCRAPER_SCRIPT)],
        )

        interval_logged = False

        while True:
            # Poll every second — keeps us responsive to shutdown / limit checks
            try:
                proc.wait(timeout=1)
                break  # scraper finished on its own
            except subprocess.TimeoutExpired:
                pass

            # Graceful shutdown requested — wait for scraper to finish naturally
            if _shutdown.is_set():
                log.info("Shutdown requested — waiting for current scrape to finish …")
                proc.wait()
                break

            elapsed = time.monotonic() - run_start

            # ── Case 1: normal interval overrun ──────────────────────────────
            if not interval_logged and elapsed >= interval_secs:
                interval_logged = True
                log.info(
                    "Scheduled interval (%.0f min) reached — scraper still running "
                    "and will finish before the next run starts. (Not a problem.)",
                    interval_secs / 60,
                )

            # ── Case 2: stuck in a continuous loop ───────────────────────────
            if elapsed >= max_runtime_secs:
                log.error(
                    "Scraper has been running for %.1f h which exceeds the "
                    "%d-hour loop-detection limit — it appears stuck. "
                    "Killing process and marking log as failed.",
                    elapsed / 3600, MAX_SCRAPE_RUNTIME_HOURS,
                )
                proc.kill()
                proc.wait()
                _mark_inprogress_logs(
                    f"Scraper exceeded the {MAX_SCRAPE_RUNTIME_HOURS}-hour "
                    "runtime limit — likely stuck in a continuous loop.",
                    status="stopped",
                )
                return False, elapsed  # restart immediately

        elapsed_total = time.monotonic() - run_start
        ok = (proc.returncode == 0)

        if ok:
            log.info("Scrape completed successfully in %.1f min", elapsed_total / 60)
        else:
            # Non-zero exit = scraper crashed / stopped mid-run.
            # The child's atexit handler already marks the MongoDB log as
            # failed, so we just report it here.
            log.error(
                "Scraper exited with code %s after %.1f min "
                "(log marked 'failed' by scraper process).",
                proc.returncode, elapsed_total / 60,
            )

        return ok, elapsed_total

    except Exception as e:
        log.error("Unexpected error launching scraper: %s", e)
        return False, time.monotonic() - run_start


def _interruptible_sleep(seconds: float):
    _shutdown.wait(timeout=seconds)


def main():
    interval_min  = _get_interval_minutes()
    interval_secs = interval_min * 60

    log.info("#" * 60)
    log.info("# JOB SCRAPER SCHEDULER")
    log.info("# Interval : %d minutes (%.1f hours)", interval_min, interval_min / 60)
    log.info("# Policy   : scraper always runs to completion; next run starts")
    log.info("#            immediately if it overran the interval, otherwise")
    log.info("#            waits out the remaining window.")
    log.info("# Script   : %s", SCRAPER_SCRIPT)
    log.info("#" * 60)

    run_count           = 0
    success_count       = 0
    fail_count          = 0
    consecutive_failures = 0

    while not _shutdown.is_set():
        run_count += 1
        log.info("--- Run #%d ---", run_count)

        ok, elapsed_secs = run_scraper(interval_secs)

        if ok:
            success_count       += 1
            consecutive_failures = 0
        else:
            fail_count           += 1
            consecutive_failures += 1

        log.info("Stats: %d runs | %d success | %d failed",
                 run_count, success_count, fail_count)

        if _shutdown.is_set():
            break

        # How long to wait before the next run:
        #   - If scraper finished within the interval → sleep the remainder
        #   - If scraper overran the interval         → start immediately (0 s wait)
        #   - If scraper failed                       → short backoff (but never longer than full interval)
        remaining_secs = max(0.0, interval_secs - elapsed_secs)

        if not ok:
            backoff_secs = min(
                RETRY_BACKOFF_MINUTES * consecutive_failures * 60,
                interval_secs,
            )
            if consecutive_failures >= MAX_CONSECUTIVE_FAILURES:
                log.warning("%d consecutive failures — backing off to full interval (%d min)",
                            consecutive_failures, interval_min)
                backoff_secs = interval_secs
            # Use whichever is shorter: natural remainder or backoff
            sleep_secs = min(remaining_secs if remaining_secs > 0 else interval_secs,
                             backoff_secs)
        else:
            sleep_secs = remaining_secs

        if sleep_secs > 0:
            next_run_at = datetime.now() + timedelta(seconds=sleep_secs)
            log.info("Next run at: %s (waiting %.1f min)",
                     next_run_at.strftime("%Y-%m-%d %H:%M:%S"), sleep_secs / 60)
            _interruptible_sleep(sleep_secs)
        else:
            log.info("Scraper overran the %d-min interval by %.1f min — "
                     "restarting immediately.", interval_min,
                     (elapsed_secs - interval_secs) / 60)

    log.info("Scheduler shut down cleanly (runs=%d, ok=%d, fail=%d)",
             run_count, success_count, fail_count)


def _handle_shutdown(signum, frame):
    log.info("Received signal %s — shutting down after current scrape finishes", signum)
    _shutdown.set()
    # Mark any in-progress logs as stopped so MongoDB is clean if the
    # scraper process is also killed along with the scheduler.
    _mark_inprogress_logs(
        "Scheduler manually stopped by developer",
        status="stopped",
    )


if __name__ == "__main__":
    signal.signal(signal.SIGINT,  _handle_shutdown)
    if hasattr(signal, 'SIGTERM'):
        signal.signal(signal.SIGTERM, _handle_shutdown)
    try:
        main()
    except KeyboardInterrupt:
        log.info("Scheduler stopped by user")
        _shutdown.set()
    sys.exit(0)
