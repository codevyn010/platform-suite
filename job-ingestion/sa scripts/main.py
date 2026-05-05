"""
SAYouth Partner API → MongoDB ingest (South Africa).

Flow: resolve date window from state → paginated fetch (100 rows, offset) →
transform each opportunity to the shared job schema → bulk upsert → advance state & log.

API: GET /Opportunity/All — date_from, date_to, offset, num_records
    https://developers.sayouth.org.za/Home/ApiDocs#tag/Opportunity/paths/~1Opportunity~1All/get
"""

from __future__ import annotations

import hashlib
import html as html_stdlib
import json
import os
import re
import uuid
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

import certifi
import requests
from dotenv import load_dotenv
from pymongo import MongoClient
from pymongo.operations import UpdateOne

SCRIPT_DIR = Path(__file__).resolve().parent
load_dotenv(SCRIPT_DIR / ".env")

# ── API ──────────────────────────────────────────────────────────────────────
SAYOUTH_API_KEY = os.environ.get("SAYOUTH_API_KEY", "").strip()
SAYOUTH_API_BASE = os.environ.get("SAYOUTH_API_BASE", "https://api.sayouth.org.za").rstrip("/")
SAYOUTH_API_VERSION = os.environ.get("SAYOUTH_API_VERSION", "1.0").strip()
SAYOUTH_REQUEST_TIMEOUT = int(os.environ.get("SAYOUTH_REQUEST_TIMEOUT", "120"))
SAYOUTH_PAGE_SIZE = int(os.environ.get("SAYOUTH_PAGE_SIZE", "100"))

# Partner API docs (stored on each source entry as ``platform_url``)
SAYOUTH_PLATFORM_DOCS_URL = os.environ.get(
    "SAYOUTH_PLATFORM_DOCS_URL",
    "https://developers.sayouth.org.za/Home/ApiDocs#tag/Opportunity/paths/~1Opportunity~1All/get",
).strip()

# First run only: lower bound for date_from when no state exists
SAYOUTH_BOOTSTRAP_DATE_FROM = os.environ.get("SAYOUTH_BOOTSTRAP_DATE_FROM", "2020-01-01").strip()

# ── Mongo ────────────────────────────────────────────────────────────────────
MONGODB_URI = os.environ.get("MONGODB_URI", "").strip()
MONGODB_DATABASE = os.environ.get("MONGODB_DATABASE", "sayouth").strip()
# Three collections (parallel to scraped_jobs / scraper_state / scraper_logs)
MONGODB_JOBS_COLLECTION = (
    os.environ.get("MONGODB_JOBS_COLLECTION")
    or os.environ.get("MONGODB_COLLECTION")
    or "sayouth_jobs"
).strip()
MONGODB_STATE_COLLECTION = os.environ.get("MONGODB_STATE_COLLECTION", "sayouth_ingest_state").strip()
MONGODB_LOGS_COLLECTION = os.environ.get("MONGODB_LOGS_COLLECTION", "sayouth_ingest_logs").strip()

# Single state document key (same idea as country in scraper_state)
INGEST_PLATFORM = os.environ.get("SAYOUTH_INGEST_PLATFORM", "sayouth").strip()

# Optional: dump last fetch JSON for debugging
SAYOUTH_SAVE_JSON = os.environ.get("SAYOUTH_SAVE_JSON", "0").strip().lower() in ("1", "true", "yes")

# Strip HTML from API text fields before Mongo write (1 = on)
SAYOUTH_STRIP_HTML = os.environ.get("SAYOUTH_STRIP_HTML", "1").strip().lower() in ("1", "true", "yes")


def strip_html(text: str | None) -> str | None:
    """Remove HTML tags and decode entities; collapse whitespace."""
    if text is None:
        return None
    s = str(text)
    if not s.strip():
        return None
    s = re.sub(r"<[^>]+>", " ", s)
    s = html_stdlib.unescape(s)
    s = re.sub(r"\s+", " ", s).strip()
    return s or None


def _mongo_client() -> MongoClient:
    if not MONGODB_URI:
        raise SystemExit("Missing MONGODB_URI in .env")
    kwargs: dict = {"serverSelectionTimeoutMS": 15000}
    if MONGODB_URI.startswith("mongodb+srv://") or "tls=true" in MONGODB_URI.lower():
        kwargs["tlsCAFile"] = certifi.where()
    return MongoClient(MONGODB_URI, **kwargs)


def _fingerprint(reference_number: str | None, group_source_id: Any) -> str:
    """Stable job id: SA Youth reference number + GroupSourceID (hashed)."""
    ref = (reference_number or "").strip()
    raw = f"sayouth|{ref}|{group_source_id}"
    return hashlib.sha256(raw.encode("utf-8")).hexdigest()


def _parse_date_loose(value: Any) -> datetime | str | None:
    if value is None:
        return None
    if isinstance(value, datetime):
        return value if value.tzinfo else value.replace(tzinfo=timezone.utc)
    s = str(value).strip()
    if not s:
        return None
    for fmt in ("%Y-%m-%d", "%Y-%m-%dT%H:%M:%S", "%Y-%m-%dT%H:%M:%SZ"):
        try:
            dt = datetime.strptime(s[:19].replace("Z", ""), fmt.replace("Z", ""))
            return dt.replace(tzinfo=timezone.utc)
        except ValueError:
            continue
    try:
        return datetime.fromisoformat(s.replace("Z", "+00:00"))
    except ValueError:
        return s


def _location_from_api(doc: dict, *, strip_markup: bool) -> str:
    parts = []
    for key in ("Location", "City", "Province"):
        v = doc.get(key)
        if v is not None and str(v).strip():
            p = str(v).strip()
            if strip_markup:
                p = strip_html(p) or p
            parts.append(p)
    return ", ".join(parts) if parts else ""


def _salary_text_from_api(doc: dict, *, strip_markup: bool) -> str:
    st = doc.get("SalaryType")
    sal = doc.get("Salary")
    bits = []
    if sal is not None and str(sal).strip():
        x = str(sal).strip()
        bits.append(strip_html(x) if strip_markup else x)
    if st is not None and str(st).strip():
        x = str(st).strip()
        bits.append(strip_html(x) if strip_markup else x)
    return " | ".join(bits) if bits else ""


def transform_opportunity(
    raw: dict[str, Any],
    *,
    run_id: str,
    now: datetime,
) -> dict[str, Any] | None:
    """Map SAYouth API row → shared job shape. Returns None if no GroupSourceID."""
    gid = raw.get("GroupSourceID")
    if gid is None:
        return None

    ref = raw.get("ReferenceNumber")
    reference_number = str(ref).strip() if ref is not None and str(ref).strip() else None

    fp = _fingerprint(reference_number, gid)
    url = (raw.get("OpportunityUrl") or "").strip() or None
    closing_raw = raw.get("OpportunityClosingDate")
    closing_dt = _parse_date_loose(closing_raw)
    today_d = datetime.now(timezone.utc).date()
    is_active = True
    if isinstance(closing_dt, datetime):
        is_active = closing_dt.date() >= today_d
    elif isinstance(closing_raw, str) and closing_raw.strip():
        # Parsed as loose string — still try simple date prefix
        try:
            d = datetime.strptime(closing_raw.strip()[:10], "%Y-%m-%d").date()
            is_active = d >= today_d
        except ValueError:
            is_active = True

    source_entry = {
        "platform": "sayouth",
        "platform_url": SAYOUTH_PLATFORM_DOCS_URL,
        "url": url,
        "last_seen": now,
        "scrape_run_id": run_id,
    }

    is_online = raw.get("IsOnline")
    if is_online is not None and not isinstance(is_online, bool):
        is_online = bool(is_online)

    sh = SAYOUTH_STRIP_HTML

    def _tx(s: Any) -> str | None:
        if s is None:
            return None
        t = str(s).strip()
        if not t:
            return None
        return strip_html(t) if sh else t

    title = _tx(raw.get("JobTitle"))
    desc = _tx(raw.get("RoleDescription"))
    req = _tx(raw.get("RoleRequirements"))
    posted_raw = raw.get("DatePosted")
    posted_parsed = _parse_date_loose(posted_raw)

    emp = _tx(raw.get("CompanyName"))
    cat = _tx(raw.get("ContractType"))
    otype = _tx(raw.get("OpportunityType"))
    edu = _tx(raw.get("CertificationDescription") or raw.get("CertificationType"))

    doc: dict[str, Any] = {
        "job_fingerprint": fp,
        "sayouth_group_source_id": gid,
        "reference_number": reference_number,
        "title": title,
        "employer": emp,
        "location": _location_from_api(raw, strip_markup=sh) or None,
        "employment_type": cat,
        "category": otype,
        "salary_text": _salary_text_from_api(raw, strip_markup=sh) or None,
        "education": edu,
        "experience": None,
        "description": desc,
        "requirements": req,
        "posted_date": posted_parsed,
        "closing_date": closing_dt if isinstance(closing_dt, datetime) else _parse_date_loose(closing_raw),
        "application_url": url,
        "source_platform": "sayouth",
        "is_online": is_online,
        "is_active": is_active,
        "sources": [source_entry],
        "_ingested_at": now,
    }
    return doc


def fetch_batch(
    *,
    date_from: str,
    date_to: str,
    offset: int,
    limit: int,
    headers: dict[str, str],
) -> list[dict[str, Any]]:
    """Single HTTP GET; returns JSON array or raises."""
    url = (
        f"{SAYOUTH_API_BASE}/Opportunity/All"
        f"?date_from={date_from}&date_to={date_to}&offset={offset}&num_records={limit}"
    )
    r = requests.get(url, headers=headers, timeout=SAYOUTH_REQUEST_TIMEOUT)
    if not r.ok:
        raise RuntimeError(f"API {r.status_code} {r.reason}: {(r.text or '')[:500]}")
    data = r.json()
    if not isinstance(data, list):
        raise RuntimeError("Expected JSON array from Opportunity/All")
    return [x for x in data if isinstance(x, dict)]


def save_batch(
    coll,
    docs: list[dict[str, Any]],
    *,
    now: datetime,
) -> tuple[int, int, int]:
    """Upsert jobs; set ``created_at`` only on insert. Returns (matched, modified, upserted)."""
    if not docs:
        return 0, 0, 0
    ops: list[UpdateOne] = []
    for d in docs:
        fp = d.get("job_fingerprint")
        if not fp:
            continue
        payload = dict(d)
        payload["updated_at"] = now
        payload["last_checked_at"] = now
        ops.append(
            UpdateOne(
                {"job_fingerprint": fp},
                {"$set": payload, "$setOnInsert": {"created_at": now}},
                upsert=True,
            )
        )
    if not ops:
        return 0, 0, 0
    res = coll.bulk_write(ops, ordered=False)
    return res.matched_count, res.modified_count, res.upserted_count


def load_date_window(state_coll) -> tuple[str, str]:
    """Return (date_from, date_to) as YYYY-MM-DD strings."""
    date_to = datetime.now(timezone.utc).strftime("%Y-%m-%d")
    doc = state_coll.find_one({"platform": INGEST_PLATFORM})
    if doc and doc.get("last_success_date_to"):
        date_from = str(doc["last_success_date_to"]).strip()[:10]
    else:
        date_from = SAYOUTH_BOOTSTRAP_DATE_FROM[:10]
    return date_from, date_to


def save_state_success(state_coll, *, date_from: str, date_to: str, jobs_total: int) -> None:
    now = datetime.now(timezone.utc)
    state_coll.update_one(
        {"platform": INGEST_PLATFORM},
        {
            "$set": {
                "platform": INGEST_PLATFORM,
                "last_success_date_from": date_from,
                "last_success_date_to": date_to,
                "last_run_at": now,
                "jobs_last_run": int(jobs_total),
                "updated_at": now,
            },
            "$setOnInsert": {"created_at": now},
        },
        upsert=True,
    )


def main() -> None:
    if not SAYOUTH_API_KEY:
        raise SystemExit("Missing SAYOUTH_API_KEY in .env")

    run_id = str(uuid.uuid4())
    started = datetime.now(timezone.utc)
    headers = {
        "accept": "application/json",
        "X-API-VERSION": SAYOUTH_API_VERSION,
        "X-API-KEY": SAYOUTH_API_KEY,
    }

    client = _mongo_client()
    db = client[MONGODB_DATABASE]
    jobs_coll = db[MONGODB_JOBS_COLLECTION]
    state_coll = db[MONGODB_STATE_COLLECTION]
    logs_coll = db[MONGODB_LOGS_COLLECTION]

    date_from, date_to = load_date_window(state_coll)
    log_doc: dict[str, Any] = {
        "platform": INGEST_PLATFORM,
        "started_at": started,
        "status": "in_progress",
        "success": None,
        "stats": {},
        "progress": {"main": 0},
        "date_window": {"date_from": date_from, "date_to": date_to},
        "fetch_run_id": run_id,
        "updated_at": started,
    }
    log_id = logs_coll.insert_one(log_doc).inserted_id

    total_fetched = 0
    sum_matched = sum_modified = sum_upserted = 0
    offset = 0
    batch_idx = 0
    batch_sizes: list[int] = []

    try:
        while True:
            batch_idx += 1
            raw_rows = fetch_batch(
                date_from=date_from,
                date_to=date_to,
                offset=offset,
                limit=SAYOUTH_PAGE_SIZE,
                headers=headers,
            )
            n = len(raw_rows)
            if n == 0:
                break
            batch_sizes.append(n)

            now = datetime.now(timezone.utc)
            transformed: list[dict[str, Any]] = []
            for raw in raw_rows:
                t = transform_opportunity(raw, run_id=run_id, now=now)
                if t:
                    transformed.append(t)

            if SAYOUTH_SAVE_JSON:
                p = SCRIPT_DIR / f"sayouth_batch_{date_from}_to_{date_to}_off{offset}.json"
                with open(p, "w", encoding="utf-8") as f:
                    json.dump(raw_rows, f, ensure_ascii=False, indent=2)

            m, mod, ups = save_batch(jobs_coll, transformed, now=now)
            sum_matched += m
            sum_modified += mod
            sum_upserted += ups
            total_fetched += n

            logs_coll.update_one(
                {"_id": log_id},
                {
                    "$set": {
                        "progress.main": total_fetched,
                        "stats.batches_done": batch_idx,
                        "updated_at": datetime.now(timezone.utc),
                    }
                },
            )

            raw_rows.clear()
            transformed.clear()

            if n < SAYOUTH_PAGE_SIZE:
                break
            offset += SAYOUTH_PAGE_SIZE

        completed = datetime.now(timezone.utc)
        save_state_success(state_coll, date_from=date_from, date_to=date_to, jobs_total=total_fetched)
        logs_coll.update_one(
            {"_id": log_id},
            {
                "$set": {
                    "completed_at": completed,
                    "status": "completed",
                    "success": True,
                    "error_message": None,
                    "stats": {
                        "jobs_fetched": total_fetched,
                        "matched": sum_matched,
                        "modified": sum_modified,
                        "upserted": sum_upserted,
                        "inserted": sum_upserted,
                        "updated": sum_modified,
                        "batches": batch_idx,
                        "batch_sizes": batch_sizes,
                    },
                    "updated_at": completed,
                }
            },
        )
        print(
            f"Done. Window {date_from} .. {date_to} | fetched={total_fetched} "
            f"(API batches: {batch_sizes}) | "
            f"matched={sum_matched} modified={sum_modified} upserted={sum_upserted} | "
            f"{MONGODB_DATABASE}.{MONGODB_JOBS_COLLECTION}"
        )
    except Exception as e:
        completed = datetime.now(timezone.utc)
        logs_coll.update_one(
            {"_id": log_id},
            {
                "$set": {
                    "completed_at": completed,
                    "status": "failed",
                    "success": False,
                    "error_message": str(e),
                    "stats": {
                        "jobs_fetched": total_fetched,
                        "matched": sum_matched,
                        "modified": sum_modified,
                        "upserted": sum_upserted,
                        "batches": batch_idx,
                    },
                    "updated_at": completed,
                }
            },
        )
        raise
    finally:
        client.close()


if __name__ == "__main__":
    main()
