from typing import List, Dict, Optional, Set
from datetime import datetime, timezone
import logging
import os
import re

from core.base import compute_fingerprint, normalize_to_schema

log = logging.getLogger("ScraperRepository")

_indexes_ensured: Set[str] = set()


def _date_str_to_int(date_val) -> int:
    """Convert a date string or datetime to a YYYYMMDD integer.

    Returns 0 for missing / unparseable values so they contribute nothing
    to the composite score.

    Examples
    --------
    "2026-04-15"  → 20260415
    "2026-03-20"  → 20260320
    None          → 0
    """
    if not date_val:
        return 0
    try:
        if isinstance(date_val, datetime):
            return int(date_val.strftime("%Y%m%d"))
        from datetime import date as _date_type
        if isinstance(date_val, _date_type):
            return int(date_val.strftime("%Y%m%d"))
        # String: take only the YYYY-MM-DD portion (ignores time component)
        s = str(date_val).strip()[:10]
        return int(s.replace("-", ""))
    except Exception:
        return 0


def compute_composite_score(job: Dict) -> float:
    """Composite score for richer-data-wins deduplication across platforms.

    Formula
    -------
    CompositeScore = (ClosingDate × 10³) + (PostedDate × 10³) + DescriptionLength

    Where ClosingDate and PostedDate are YYYYMMDD integers (e.g. 2026-04-15
    → 20260415).  A job with a later closing date always outranks one with an
    earlier date; posted_date breaks ties; description length is the final
    tiebreaker within the same day.

    This means:
      - The most recently closing, most recently posted, most detailed version
        of a job wins when the same job appears on multiple platforms.
      - Missing dates contribute 0, so a record with dates always outranks one
        without dates, driving the system toward richer data.
    """
    normalized = normalize_to_schema(job)

    closing_int = _date_str_to_int(normalized.get('closing_date'))
    posted_int  = _date_str_to_int(normalized.get('posted_date'))
    desc_len    = len(normalized.get('description') or '')

    return float(closing_int * 1_000 + posted_int * 1_000 + desc_len)


def sanitize_jobs(jobs: List[Dict]) -> List[Dict]:
    cleaned = []
    for j in jobs:
        clean_j = j.copy()
        for k, v in clean_j.items():
            if isinstance(v, str):
                v = re.sub(r'[\x00-\x1F\x7F-\x9F]', '', v)
                if v.lower() == 'null' or v.strip() == '':
                    clean_j[k] = None
                else:
                    clean_j[k] = v.strip()
        cleaned.append(clean_j)
    return cleaned


def connect_mongo(env_prefix: str = ""):
    from motor.motor_asyncio import AsyncIOMotorClient
    import certifi

    prefix = f"{env_prefix}_" if env_prefix else ""

    uri = (
        os.getenv(f"{prefix}MONGODB_URI")
        or os.getenv("APPLICATION_MONGODB_URI")
        or os.getenv("MONGODB_URI")
    )
    if not uri:
        raise ValueError(
            f"MongoDB URI not set. Configure {prefix}MONGODB_URI, APPLICATION_MONGODB_URI, "
            "or MONGODB_URI via environment variables."
        )
    name = (
        os.getenv(f"{prefix}DATABASE_NAME")
        or os.getenv("APPLICATION_DATABASE_NAME", "jobs")
    )
    coll = (
        os.getenv(f"{prefix}COLLECTION_NAME")
        or os.getenv("APPLICATION_COLLECTION_NAME", "ScrapedJobs")
    )
    logs_coll = (
        os.getenv(f"{prefix}LOGS_COLLECTION_NAME")
        or os.getenv("APPLICATION_LOGS_COLLECTION_NAME", "scraping-logs")
    )

    # tlsCAFile fixes [SSL: CERTIFICATE_VERIFY_FAILED] on macOS (Python.org installs)
    client = AsyncIOMotorClient(uri, tlsCAFile=certifi.where())
    db = client[name]
    return client, db[coll], db[logs_coll]


async def ensure_indexes(jobs_collection, collection_id: str = ""):
    global _indexes_ensured
    # Key by collection name so TESTzambia gets its own indexes (env_prefix alone would reuse ScrapedJobs cache)
    key = getattr(jobs_collection, "name", collection_id or "default")
    if key in _indexes_ensured:
        return
    try:
        await jobs_collection.create_index("job_fingerprint", unique=True)
        await jobs_collection.create_index("closing_date")
        await jobs_collection.create_index("last_checked_at")
        await jobs_collection.create_index([("composite_score", -1)])
        await jobs_collection.create_index("is_active")
        log.info("Indexes ensured: job_fingerprint (unique), closing_date, last_checked_at, composite_score (desc), is_active")
        _indexes_ensured.add(key)
    except Exception as e:
        log.warning(f"Failed to create indexes: {e}")


def _build_upsert_pipeline(job: Dict, platform: str, scrape_run_id: str) -> list:
    """Build the aggregation-pipeline update for a single job upsert.
    Implements richer-data-wins: if incoming composite_score >= existing, all fields are replaced."""
    now = datetime.now(timezone.utc)
    fingerprint = compute_fingerprint(job)
    incoming_score = compute_composite_score(job)

    # Use the platform key the scraper stamped on the job (e.g. "gozambiajobs",
    # "brightermonday") rather than the country-level label (e.g. "zambia",
    # "kenya") that the caller passes in.  This keeps source entries accurate
    # when the same job is found across multiple platforms.
    source_platform = job.get('source_platform') or platform

    source_entry = {
        "platform": source_platform,
        "url": job.get('application_url'),
        "last_seen": now,
        "scrape_run_id": scrape_run_id,
    }

    new_fields = normalize_to_schema(job)
    new_fields["job_fingerprint"] = fingerprint
    new_fields["source_platform"] = source_platform
    new_fields["composite_score"] = incoming_score
    new_fields["is_active"] = True   # scraped jobs are always active; deactivated by maintenance later

    conditional_fields = {}
    for field_name, field_value in new_fields.items():
        if field_value is not None:
            # Score-based comparison: higher score wins; but always fill in a
            # previously-null field even when the incoming score is lower.
            conditional_fields[field_name] = {
                "$cond": [
                    {"$gte": [incoming_score, {"$ifNull": ["$composite_score", 0]}]},
                    field_value,                              # score wins → write new value
                    {"$ifNull": [f"${field_name}", field_value]},  # keep existing or fill null
                ]
            }
        else:
            # Incoming value is null — never overwrite an existing non-null value with null.
            conditional_fields[field_name] = {"$ifNull": [f"${field_name}", None]}

    pipeline = [
        {
            "$set": {
                **conditional_fields,
                "sources": {
                    "$cond": [
                        {"$ifNull": ["$sources", False]},
                        {
                            "$concatArrays": [
                                {
                                    "$filter": {
                                        "input": "$sources",
                                        "as": "s",
                                        # Remove stale entry for this specific platform
                                        # before appending the fresh one.
                                        "cond": {"$ne": ["$$s.platform", source_platform]},
                                    }
                                },
                                [source_entry],
                            ]
                        },
                        [source_entry],
                    ]
                },
                "last_checked_at": now,
                "updated_at": now,
                "created_at": {"$ifNull": ["$created_at", now]},
            }
        }
    ]

    return fingerprint, pipeline


async def save_jobs_mongo(jobs: List[Dict], platform: str, env_prefix: str = "") -> Dict:
    from pymongo import UpdateOne

    client, jobs_collection, logs_collection = connect_mongo(env_prefix)
    await ensure_indexes(jobs_collection, env_prefix)

    if not jobs:
        client.close()
        return {'inserted': 0, 'updated': 0, 'failed': 0}

    jobs = sanitize_jobs(jobs)
    scrape_run_id = datetime.now(timezone.utc).isoformat()
    operations = []

    for job in jobs:
        fingerprint, pipeline = _build_upsert_pipeline(job, platform, scrape_run_id)
        operations.append(
            UpdateOne({"job_fingerprint": fingerprint}, pipeline, upsert=True)
        )

    if not operations:
        client.close()
        return {'inserted': 0, 'updated': 0, 'failed': 0}

    try:
        result = await jobs_collection.bulk_write(operations)
        stats = {
            'inserted': result.upserted_count,
            'updated': result.modified_count,
            'matched': result.matched_count,
        }
    except Exception as e:
        log.error(f"Bulk write failed: {e}")
        stats = {'error': str(e)}

    client.close()
    return stats


async def save_single_job_mongo(job: Dict, platform: str, env_prefix: str = "") -> Dict:
    client, jobs_collection, _ = connect_mongo(env_prefix)
    await ensure_indexes(jobs_collection, env_prefix)

    job = sanitize_jobs([job])[0]
    scrape_run_id = datetime.now(timezone.utc).isoformat()
    fingerprint, pipeline = _build_upsert_pipeline(job, platform, scrape_run_id)

    try:
        result = await jobs_collection.update_one(
            {"job_fingerprint": fingerprint},
            pipeline,
            upsert=True,
        )
        stats = {
            "inserted": 1 if result.upserted_id is not None else 0,
            "updated": result.modified_count,
            "matched": result.matched_count,
        }
    except Exception as e:
        log.error(f"Single-job write failed: {e}")
        stats = {"error": str(e)}

    client.close()
    return stats


def save_job_mongo_sync(job: Dict, platform: str, env_prefix: str = "") -> Dict:
    """Synchronous wrapper for worker threads that stream DB writes."""
    import asyncio
    return asyncio.run(save_single_job_mongo(job, platform, env_prefix))


def save_jobs_mongo_sync(jobs: List[Dict], platform: str, env_prefix: str = "") -> Dict:
    """Synchronous batch save for use from sync/threaded code."""
    import asyncio
    return asyncio.run(save_jobs_mongo(jobs, platform, env_prefix))


async def remove_expired_jobs(env_prefix: str = "") -> Dict:
    """Soft-delete expired jobs by setting is_active=False when closing_date is in the past.

    Jobs are never deleted — they are retained for historical records. The flag
    is_active=True is also restored for any job whose closing_date is today or
    in the future (handles re-posted jobs or corrected closing dates).

    Handles both ISO string (YYYY-MM-DD) and BSON Date closing_date types.
    Jobs with closing_date=null are left unchanged (is_active stays True).
    """
    client, jobs_collection, _ = connect_mongo(env_prefix)
    await ensure_indexes(jobs_collection, env_prefix)
    log.debug(
        "is_active maintenance target: %s.%s",
        jobs_collection.database.name,
        jobs_collection.name,
    )

    now = datetime.now(timezone.utc)
    today_str = now.date().isoformat()
    start_of_today = now.replace(hour=0, minute=0, second=0, microsecond=0)
    deactivated = 0
    reactivated = 0
    errors = 0

    try:
        # ── Deactivate: closing_date is in the past ───────────────────────────
        expired_string = {
            "$and": [
                {"closing_date": {"$type": "string"}},
                {"closing_date": {"$nin": [None, ""]}},
                {"closing_date": {"$lt": today_str}},
            ]
        }
        expired_date = {
            "$and": [
                {"closing_date": {"$type": "date"}},
                {"closing_date": {"$lt": start_of_today}},
            ]
        }
        expired_filter = {"$or": [expired_string, expired_date]}
        result = await jobs_collection.update_many(
            {**expired_filter, "is_active": {"$ne": False}},
            {"$set": {"is_active": False, "updated_at": now}},
        )
        deactivated = result.modified_count

        # ── Reactivate: closing_date is today or in the future ────────────────
        active_string = {
            "$and": [
                {"closing_date": {"$type": "string"}},
                {"closing_date": {"$nin": [None, ""]}},
                {"closing_date": {"$gte": today_str}},
            ]
        }
        active_date = {
            "$and": [
                {"closing_date": {"$type": "date"}},
                {"closing_date": {"$gte": start_of_today}},
            ]
        }
        # Also mark jobs with no closing_date as active (open-ended listings)
        no_closing = {"closing_date": {"$in": [None, ""]}}
        active_filter = {"$or": [active_string, active_date, no_closing]}
        result = await jobs_collection.update_many(
            {**active_filter, "is_active": {"$ne": True}},
            {"$set": {"is_active": True, "updated_at": now}},
        )
        reactivated = result.modified_count

    except Exception as e:
        log.error(f"is_active maintenance failed: {e}", exc_info=True)
        errors += 1
    finally:
        client.close()

    summary = {"deactivated": deactivated, "reactivated": reactivated, "errors": errors}
    log.info(f"is_active maintenance: {summary}")
    return summary


async def backfill_missing_fields(env_prefix: str = "", batch_limit: int = 500) -> Dict:
    """For every job document that has a `description` but is missing `requirements`
    (or `education` / `experience`), extract those fields from the stored description
    and write them back — no re-scraping needed.

    Called automatically at the end of each country's scrape run.
    Returns a summary dict: {scanned, updated, skipped}.
    """
    from core.base import (
        extract_requirements_section,
        extract_education_from_text,
        extract_experience_from_text,
        validate_extracted_field,
    )
    from datetime import datetime, timezone

    client, jobs_collection, _ = connect_mongo(env_prefix)
    now = datetime.now(timezone.utc)
    scanned = updated = skipped = 0

    try:
        cursor = jobs_collection.find(
            {
                "description": {"$exists": True, "$nin": [None, ""]},
                "$or": [
                    {"requirements": {"$exists": False}},
                    {"requirements": None},
                    {"requirements": ""},
                ],
            },
            {"_id": 1, "title": 1, "employer": 1, "description": 1, "education": 1, "experience": 1},
        ).limit(batch_limit)

        docs = await cursor.to_list(length=batch_limit)
        scanned = len(docs)

        bulk_ops = []
        from pymongo import UpdateOne

        for doc in docs:
            label = f"{doc.get('title', '?')} @ {doc.get('employer', '?')}"
            desc = doc.get("description") or ""
            if not desc or len(desc) < 30:
                log.debug("  [backfill] SKIP (desc too short, %d chars): %s", len(desc), label)
                skipped += 1
                continue

            # Detect broken HTTP fetches where raw HTML/JSON was stored instead of text
            if re.search(r'^\s*(\{.*?"@context"|window\.\$jBoard|<!DOCTYPE|<html)', desc, re.I):
                log.debug("  [backfill] SKIP (malformed desc - raw HTML/JSON stored): %s", label)
                skipped += 1
                continue

            # Log a snippet so we can diagnose why extraction fails
            _snippet = desc[:300].replace('\n', ' ')


            requirements = extract_requirements_section(desc)

            # Only back-fill education/experience when they're also missing
            education = doc.get("education")
            if not education:
                education = validate_extracted_field(extract_education_from_text(desc))

            experience = doc.get("experience")
            if not experience:
                experience = validate_extracted_field(extract_experience_from_text(desc))

            # Skip if nothing was extracted (avoids pointless writes)
            if not requirements and not education and not experience:
                log.debug("  [backfill] SKIP (nothing extracted): %s | desc: %s", label, _snippet)
                skipped += 1
                continue

            filled = [f for f, v in [("req", requirements), ("edu", education), ("exp", experience)] if v]
            log.debug("  [backfill] UPDATE (%s): %s", ", ".join(filled), label)

            set_fields: Dict = {"updated_at": now}
            if requirements:
                set_fields["requirements"] = requirements
            if education:
                set_fields["education"] = education
            if experience:
                set_fields["experience"] = experience

            bulk_ops.append(UpdateOne({"_id": doc["_id"]}, {"$set": set_fields}))
            updated += 1

        if bulk_ops:
            await jobs_collection.bulk_write(bulk_ops, ordered=False)

    except Exception as e:
        log.error("backfill_missing_fields failed: %s", e, exc_info=True)
    finally:
        client.close()

    summary = {"scanned": scanned, "updated": updated, "skipped": skipped}
    log.info("Missing-fields back-fill: %s", summary)
    return summary


async def get_recent_fingerprints(platform: str, env_prefix: str = "", limit: int = 2000) -> Set[str]:
    client, jobs_collection, _ = connect_mongo(env_prefix)
    try:
        cursor = jobs_collection.find(
            {"sources.platform": platform},
            {"job_fingerprint": 1, "_id": 0},
        ).sort("last_checked_at", -1).limit(limit)

        fingerprints: Set[str] = set()
        async for doc in cursor:
            fp = doc.get('job_fingerprint')
            if fp:
                fingerprints.add(fp)

        log.info(f"Retrieved {len(fingerprints)} fingerprints for {platform}")
        return fingerprints
    except Exception as e:
        log.error(f"Failed to retrieve fingerprints for {platform}: {e}")
        return set()
    finally:
        client.close()


async def open_scrape_log(platform: str, env_prefix: str = "") -> Optional[str]:
    """Insert an in-progress log document as soon as scraping starts.

    Returns the string representation of the inserted document's _id so
    that log_scrape() / update_scrape_log() can UPDATE it during the run.
    """
    client, _, logs_collection = connect_mongo(env_prefix)
    try:
        doc = {
            "platform":      platform,
            "started_at":    datetime.now(timezone.utc),
            "completed_at":  None,
            "stats":         None,
            "success":       False,
            "status":        "in_progress",
            "error_message": None,
            "progress":      {},
        }
        result = await logs_collection.insert_one(doc)
        return str(result.inserted_id)
    except Exception as e:
        log.warning(f"Could not open scrape log for '{platform}': {e}")
        return None
    finally:
        client.close()


def _parse_log_object_id(log_id: str):
    """Return ObjectId from log id string, or None if invalid."""
    from bson import ObjectId
    from bson.errors import InvalidId

    if not log_id or not str(log_id).strip():
        return None
    try:
        return ObjectId(str(log_id).strip())
    except InvalidId:
        log.error("Invalid scrape log_id (not a valid ObjectId): %r", log_id)
        return None


def _coerce_log_stats(d: Dict) -> Dict:
    """Ensure numeric stats for MongoDB (None-safe; avoids missing $set values)."""
    def n(key: str, default: int = 0) -> int:
        v = d.get(key, default)
        try:
            return int(v) if v is not None else default
        except (TypeError, ValueError):
            return default

    inserted = n("inserted", 0)
    jobs_scraped = n("jobs_scraped", 0)
    if jobs_scraped == 0 and inserted > 0:
        jobs_scraped = inserted
    total = n("total_jobs", 0)
    if jobs_scraped == 0 and total > 0:
        jobs_scraped = total
    return {
        "jobs_scraped": jobs_scraped,
        "inserted": inserted,
        "updated": n("updated", 0),
        "matched": n("matched", 0),
    }


async def update_scrape_log(
    log_id: str,
    env_prefix: str,
    progress_key: str,
    jobs_count: int,
    live_stats: Optional[Dict] = None,
):
    """Write incremental progress into the log document while scraping is still running.

    Called after each pass (Zambia) or platform (Kenya).
    - progress_key  : e.g. "pass1_categories", "brightermonday"
    - jobs_count    : unique jobs collected so far in this run
    - live_stats    : optional {inserted, updated, matched} tallied so far from DB writes
    """
    oid = _parse_log_object_id(log_id)
    if not oid:
        return
    client, _, logs_collection = connect_mongo(env_prefix)
    try:
        fields: Dict = {
            f"progress.{progress_key}": jobs_count,
            "updated_at": datetime.now(timezone.utc),
        }
        if live_stats:
            # Write live stats so MongoDB shows real numbers before the run ends
            fields["stats"] = _coerce_log_stats(
                {
                    "jobs_scraped": jobs_count,
                    "inserted": live_stats.get("inserted", 0),
                    "updated": live_stats.get("updated", 0),
                    "matched": live_stats.get("matched", 0),
                }
            )
        result = await logs_collection.update_one(
            {"_id": oid},
            {"$set": fields},
        )
        if result.matched_count == 0:
            log.error(
                "update_scrape_log: no document matched _id=%s (wrong DB/collection or deleted?)",
                oid,
            )
    except Exception as e:
        log.error(f"Could not update scrape log progress: {e}", exc_info=True)
    finally:
        client.close()


async def log_scrape(
    platform: str,
    stats: Dict,
    env_prefix: str = "",
    success: bool = True,
    error_message: Optional[str] = None,
    log_id: Optional[str] = None,
    status: Optional[str] = None,
):
    """Complete (or fail/stop) a scrape-log document.

    status values:
      "completed" — finished successfully
      "failed"    — crashed or exited with an error
      "stopped"   — deliberately stopped by the developer or scheduler

    If *status* is not given it defaults to "completed" when success=True,
    "failed" otherwise.  Pass status="stopped" explicitly for manual stops.

    If *log_id* is provided the existing in-progress document is updated
    in-place; otherwise a new flat document is inserted (fallback).
    """
    client, _, logs_collection = connect_mongo(env_prefix)
    try:
        final_status = status if status else ("completed" if success else "failed")
        normalised_stats = _coerce_log_stats(stats or {})
        now = datetime.now(timezone.utc)

        oid = _parse_log_object_id(log_id) if log_id else None
        if log_id and oid:
            result = await logs_collection.update_one(
                {"_id": oid},
                {"$set": {
                    "completed_at":  now,
                    "stats":         normalised_stats,
                    "success":       success,
                    "status":        final_status,
                    "error_message": error_message,
                }},
            )
            if result.matched_count == 0:
                log.error(
                    "log_scrape: no document matched _id=%s — stats not written. "
                    "Check ZAMBIA_DATABASE_NAME and logs collection name match open_scrape_log.",
                    oid,
                )
                # Fallback: insert a completed row so stats are not lost entirely.
                await logs_collection.insert_one({
                    "platform":      platform,
                    "started_at":    now,
                    "completed_at":  now,
                    "stats":         normalised_stats,
                    "success":       success,
                    "status":        final_status,
                    "error_message": error_message,
                    "orphan_note":   f"update missed in-progress doc _id={log_id}",
                })
        elif log_id and not oid:
            log.error(
                "log_scrape: invalid log_id=%r — inserting completion doc without link",
                log_id,
            )
            await logs_collection.insert_one({
                "platform":      platform,
                "started_at":    now,
                "completed_at":  now,
                "stats":         normalised_stats,
                "success":       success,
                "status":        final_status,
                "error_message": error_message,
            })
        else:
            await logs_collection.insert_one({
                "platform":      platform,
                "started_at":    now,
                "completed_at":  now,
                "stats":         normalised_stats,
                "success":       success,
                "status":        final_status,
                "error_message": error_message,
            })
    except Exception as e:
        log.error(f"Could not complete scrape log for '{platform}': {e}", exc_info=True)
    finally:
        client.close()


# ── Incremental state ─────────────────────────────────────────────────────────

async def get_scrape_state(country: str, env_prefix: str = "") -> Dict:
    """Read the last-run state for a country from the ``scrape_state`` collection.

    Returns a dict with:
      - ``last_cutoff_date`` (str YYYY-MM-DD) — the cutoff used in the last run
      - ``last_run_at``      (datetime UTC)   — when that run completed
      - ``jobs_collected``   (int)            — jobs scraped in that run

    Returns an empty dict when no state exists (first ever run).
    """
    client, _, logs_collection = connect_mongo(env_prefix)
    try:
        state_coll = logs_collection.database["scrape_state"]
        doc = await state_coll.find_one({"country": country})
        if doc:
            return {
                "last_cutoff_date": doc.get("last_cutoff_date"),
                "last_run_at":      doc.get("last_run_at"),
                "jobs_collected":   doc.get("jobs_collected", 0),
            }
        return {}
    except Exception as e:
        log.warning(f"[{country}] Could not read scrape state: {e}")
        return {}
    finally:
        client.close()


async def set_scrape_state(
    country: str,
    cutoff_date: str,
    env_prefix: str = "",
    jobs_collected: int = 0,
) -> None:
    """Persist the cutoff date from a successful run so the next run continues from there.

    Called only on success — failed runs do NOT update the state so the next
    run automatically retries from the same window.
    """
    client, _, logs_collection = connect_mongo(env_prefix)
    try:
        state_coll = logs_collection.database["scrape_state"]
        await state_coll.update_one(
            {"country": country},
            {"$set": {
                "country":          country,
                "last_cutoff_date": cutoff_date,
                "last_run_at":      datetime.now(timezone.utc),
                "jobs_collected":   jobs_collected,
            }},
            upsert=True,
        )
        log.info(f"[{country}] Scrape state saved: last_cutoff_date={cutoff_date}, jobs={jobs_collected}")
    except Exception as e:
        log.warning(f"[{country}] Could not save scrape state: {e}")
    finally:
        client.close()