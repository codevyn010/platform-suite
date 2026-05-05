from datetime import datetime, timedelta, timezone
from dateutil.relativedelta import relativedelta
from dateutil import parser as dateutil_parser
import re
from typing import Optional
import logging

logger = logging.getLogger(__name__)


def parse_job_date(date_string: Optional[str]) -> Optional[datetime]:
    """
    Parse both relative and absolute date formats.

    Handles:
    - Relative: "today", "3 days ago", "1 week ago", "2 months ago"
    - Absolute: "Feb 1, 2026", "2026-02-01", "01/02/2026"
    - Short forms: "2d", "1w", "3m", "8h ago"
    """
    if not date_string:
        return None

    clean_string = date_string.strip()
    prefixes = ['deadline:', 'posted:', 'closing date:', 'expires:', 'apply by:']
    for prefix in prefixes:
        if clean_string.lower().startswith(prefix):
            clean_string = clean_string[len(prefix):].strip()

    parsed = _parse_date_string_internal(clean_string)
    if parsed:
        return parsed

    if '\n' in date_string or len(date_string) > 20:
        return extract_date_from_text(date_string)

    return None


def _parse_date_string_internal(date_string: str) -> Optional[datetime]:
    if not date_string:
        return None

    try:
        now = datetime.now(timezone.utc)
        normalized = date_string.lower().strip()

        if normalized == "today":
            return now.replace(hour=0, minute=0, second=0, microsecond=0)

        if normalized == "yesterday":
            return (now - timedelta(days=1)).replace(hour=0, minute=0, second=0, microsecond=0)

        match = re.search(r'(\d+)\s*h(?:ours?)?\s*ago', normalized)
        if match:
            return now - timedelta(hours=int(match.group(1)))

        match = re.search(r'(\d+)\s*days?\s*ago', normalized)
        if match:
            return now - timedelta(days=int(match.group(1)))

        match = re.search(r'(\d+)\s*weeks?\s*ago', normalized)
        if match:
            return now - relativedelta(weeks=int(match.group(1)))

        match = re.search(r'(\d+)\s*months?\s*ago', normalized)
        if match:
            return now - relativedelta(months=int(match.group(1)))

        match = re.search(r'(\d+)\s*years?\s*ago', normalized)
        if match:
            return now - relativedelta(years=int(match.group(1)))

        match = re.search(r'(\d+)\s*([hdwmy])\s+ago', normalized)
        if match:
            value = int(match.group(1))
            unit = match.group(2)
            if unit == 'h': return now - timedelta(hours=value)
            if unit == 'd': return now - timedelta(days=value)
            if unit == 'w': return now - relativedelta(weeks=value)
            if unit == 'm': return now - relativedelta(months=value)
            if unit == 'y': return now - relativedelta(years=value)

        match = re.search(r'(\d+)\s*([hdwmy])$', normalized)
        if match:
            value = int(match.group(1))
            unit = match.group(2)
            if unit == 'h': return now - timedelta(hours=value)
            if unit == 'd': return now - timedelta(days=value)
            if unit == 'w': return now - relativedelta(weeks=value)
            if unit == 'm': return now - relativedelta(months=value)
            if unit == 'y': return now - relativedelta(years=value)

        try:
            parsed = dateutil_parser.parse(date_string, fuzzy=True)
            if parsed.tzinfo is None:
                parsed = parsed.replace(tzinfo=timezone.utc)
            return parsed.replace(hour=0, minute=0, second=0, microsecond=0)
        except (ValueError, TypeError):
            pass

        logger.warning(f"Could not parse date string: '{date_string}'")
        return None

    except Exception as e:
        logger.error(f"Error parsing date '{date_string}': {e}")
        return None


def extract_expiry_date(text: str) -> Optional[datetime]:
    """Extract closing/deadline date from job description text.

    Handles patterns like:
      - "Closing Date: 20 March 2026"
      - "Closing Date: Friday, 20 March 2026"   (day-of-week prefix)
      - "Application Deadline: March 20, 2026"
      - "Applications close on 20 March 2026"
      - "Closing Date: 2026-04-15"              (ISO format)
    """
    if not text:
        return None

    # Normalise ordinals: 20th → 20, 1st → 1, etc.
    text_clean = re.sub(r'(\d+)\s*(?:st|nd|rd|th)\b', r'\1', text, flags=re.I)

    labels = (
        r'(?:Closing\s+Date|Application\s+(?:Deadline|Closes?|Due\s+Date)|'
        r'Deadline\s+(?:for\s+Application|Date)?|'
        r'Apply\s+(?:By|Before|On)|'
        r'Submit(?:s|ted)?\s+(?:By|Before|On)|'
        r'Applications?\s+(?:Close[sd]?|Due)\s*(?:on|by)?|'
        r'Closing|Expiry\s+Date|Expires?\s+(?:on)?|'
        r'Last\s+Date\s+(?:of\s+)?(?:Application|Submission))'
    )
    month_pattern = (
        r'(?:Jan(?:uary)?|Feb(?:ruary)?|Mar(?:ch)?|Apr(?:il)?|May|Jun(?:e)?|'
        r'Jul(?:y)?|Aug(?:ust)?|Sep(?:tember)?|Oct(?:ober)?|Nov(?:ember)?|Dec(?:ember)?)'
    )
    day_of_week = (
        r'(?:Monday|Tuesday|Wednesday|Thursday|Friday|Saturday|Sunday)'
    )
    # Optional "Friday, " or "Friday " prefix before the date
    dow_prefix = rf'(?:{day_of_week},?\s+)?'

    patterns = [
        # ISO date after label: "Closing Date: 2026-04-15"
        rf'{labels}\s*[:\-]?\s*(\d{{4}}-\d{{2}}-\d{{2}})',
        # DD Month YYYY (with optional day-of-week): "Closing Date: Friday, 20 March 2026"
        rf'{labels}\s*[:\-]?\s*{dow_prefix}(\d{{1,2}}\s+{month_pattern}\s+\d{{4}})',
        # Month DD, YYYY: "Deadline: March 20, 2026"
        rf'{labels}\s*[:\-]?\s*{dow_prefix}({month_pattern}\s+\d{{1,2}},?\s+\d{{4}})',
        # "Applications close on Friday, 20 March 2026"  (label already has "on")
        rf'{labels}\s+{dow_prefix}(\d{{1,2}}\s+{month_pattern}\s+\d{{4}})',
    ]
    for pattern in patterns:
        match = re.search(pattern, text_clean, re.I)
        if match:
            parsed = parse_job_date(match.group(1))
            if parsed:
                return parsed
    return None


def extract_posted_date(text: str) -> Optional[datetime]:
    if not text:
        return None
    text_clean = re.sub(r'(\d+)(st|nd|rd|th)', r'\1', text, flags=re.I)
    labels = r'(?:Posted|On)'
    month_pattern = (
        r'(?:Jan(?:uary)?|Feb(?:ruary)?|Mar(?:ch)?|Apr(?:il)?|May|Jun(?:e)?|'
        r'Jul(?:y)?|Aug(?:ust)?|Sep(?:tember)?|Oct(?:ober)?|Nov(?:ember)?|Dec(?:ember)?)'
    )

    patterns = [
        rf'{labels}\s*[:\-]?\s*(\d{{1,2}}\s+{month_pattern}\s+\d{{4}})',
        rf'{labels}\s*[:\-]?\s*({month_pattern}\s+\d{{1,2}},?\s+\d{{4}})',
    ]
    for pattern in patterns:
        match = re.search(pattern, text_clean, re.I)
        if match:
            parsed = parse_job_date(match.group(1))
            if parsed:
                return parsed
    return None


def extract_date_from_text(text: str) -> Optional[datetime]:
    if not text:
        return None
    text_clean = re.sub(r'(\d+)(st|nd|rd|th)', r'\1', text, flags=re.I)
    month_pattern = (
        r'(?:Jan(?:uary)?|Feb(?:ruary)?|Mar(?:ch)?|Apr(?:il)?|May|Jun(?:e)?|'
        r'Jul(?:y)?|Aug(?:ust)?|Sep(?:tember)?|Oct(?:ober)?|Nov(?:ember)?|Dec(?:ember)?)'
    )

    patterns = [
        rf'(\d{{1,2}}\s+{month_pattern}\s+\d{{4}})',
        rf'({month_pattern}\s+\d{{1,2}},?\s+\d{{4}})',
        r'(\d{4}-\d{2}-\d{2})',
        r'(\d{1,2}[/-]\d{1,2}[/-]\d{4})',
    ]
    for pattern in patterns:
        match = re.search(pattern, text_clean, re.I)
        if match:
            date_str = match.group(1) if match.lastindex and match.lastindex >= 1 else match.group(0)
            parsed = parse_job_date(date_str)
            if parsed:
                return parsed
    return None


def is_job_fresh(posted_date: Optional[datetime], cutoff_date: datetime) -> bool:
    if not posted_date:
        return True
    return posted_date >= cutoff_date


def format_relative_date(dt: datetime) -> str:
    now = datetime.now(timezone.utc)

    if dt.tzinfo is None:
        dt = dt.replace(tzinfo=timezone.utc)

    delta = now - dt

    if delta.days == 0:
        if delta.seconds < 3600:
            minutes = delta.seconds // 60
            return f"{minutes} minute{'s' if minutes != 1 else ''} ago"
        else:
            hours = delta.seconds // 3600
            return f"{hours} hour{'s' if hours != 1 else ''} ago"
    elif delta.days == 1:
        return "1 day ago"
    elif delta.days < 7:
        return f"{delta.days} days ago"
    elif delta.days < 30:
        weeks = delta.days // 7
        return f"{weeks} week{'s' if weeks != 1 else ''} ago"
    elif delta.days < 365:
        months = delta.days // 30
        return f"{months} month{'s' if months != 1 else ''} ago"
    else:
        years = delta.days // 365
        return f"{years} year{'s' if years != 1 else ''} ago"
