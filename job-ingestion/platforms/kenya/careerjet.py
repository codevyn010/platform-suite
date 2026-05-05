from typing import Dict, Optional
from selenium.webdriver.common.by import By
from selenium.webdriver.support.ui import WebDriverWait
import logging
import re
import html as _html_mod

from core.base import (
    normalize_employment_type,
    extract_salary, extract_education_from_text, extract_experience_from_text,
    extract_requirements_section, validate_extracted_field,
    http_get_html, extract_json_ld_jobs,
)
from core.date_utils import extract_expiry_date

log = logging.getLogger("scraper.careerjet")

_DETAIL_READY_TIMEOUT = 8
_DETAIL_MIN_DESC_LEN  = 100

# Maps JSON-LD employmentType enum values → human-readable strings
_EMPLOYMENT_TYPE_MAP = {
    'FULL_TIME':   'Full-time',
    'PART_TIME':   'Part-time',
    'CONTRACTOR':  'Contract',
    'TEMPORARY':   'Temporary',
    'INTERN':      'Internship',
    'VOLUNTEER':   'Volunteer',
    'PER_DIEM':    'Per Diem',
    'OTHER':       'Other',
}


def _clean_html_description(raw: str) -> str:
    """Strip HTML tags and normalise whitespace from a raw HTML description."""
    text = _html_mod.unescape(
        re.sub(r' {2,}', ' ',
            re.sub(r'\n{3,}', '\n\n',
                re.sub(r'<[^>]+>', '\n', raw).strip()
            )
        )
    )
    return text


def _build_salary_from_ld(item: dict) -> Optional[str]:
    """Build a human-readable salary string from JSON-LD baseSalary."""
    base = item.get('baseSalary', {})
    if not base:
        return None
    value   = base.get('value', {})
    currency = base.get('currency', '')
    min_val  = value.get('minValue')
    max_val  = value.get('maxValue')
    unit     = value.get('unitText', '').lower()   # MONTH, YEAR, HOUR, etc.

    unit_label = {'month': '/month', 'year': '/year', 'hour': '/hour'}.get(unit, '')

    if min_val and max_val:
        return f"{currency} {int(min_val):,} - {int(max_val):,}{unit_label}".strip()
    if min_val:
        return f"{currency} {int(min_val):,}{unit_label}".strip()
    if max_val:
        return f"{currency} {int(max_val):,}{unit_label}".strip()
    return None


def _extract_from_json_ld(ld_items: list) -> dict:
    """Pull every available field out of a list of JSON-LD JobPosting dicts.

    Returns a flat dict with keys matching our job schema.  Any field not
    found in the JSON-LD is omitted so card-level values are used as fallback.
    """
    result = {}
    for item in ld_items:
        if item.get('@type') != 'JobPosting':
            continue

        if item.get('title') and 'title' not in result:
            result['title'] = item['title']

        org = item.get('hiringOrganization', {})
        if org.get('name') and 'company' not in result:
            result['company'] = org['name']

        loc = item.get('jobLocation', {})
        addr = loc.get('address', {}) if isinstance(loc, dict) else {}
        city = addr.get('addressLocality') or addr.get('addressRegion')
        if city and 'location' not in result:
            result['location'] = city

        if item.get('employmentType') and 'employment_type' not in result:
            raw_et = item['employmentType']
            if isinstance(raw_et, list):
                raw_et = raw_et[0] if raw_et else None
            if raw_et:
                raw_et_str = str(raw_et)
                result['employment_type'] = _EMPLOYMENT_TYPE_MAP.get(
                    raw_et_str.upper(), normalize_employment_type(raw_et_str)
                )

        if item.get('datePosted') and 'posted_date' not in result:
            result['posted_date'] = item['datePosted']

        if item.get('validThrough') and 'expiry_date' not in result:
            result['expiry_date'] = item['validThrough']

        salary_str = _build_salary_from_ld(item)
        if salary_str and 'salary' not in result:
            result['salary'] = salary_str

        if item.get('description') and 'description' not in result:
            result['description'] = _clean_html_description(item['description'])

        # occupationalCategory can be a string or a list — normalise to string
        cat = item.get('occupationalCategory')
        if cat and 'category' not in result:
            result['category'] = cat if isinstance(cat, str) else ', '.join(cat)

    return result


def parse_job_card(driver, card_element, config, selectors) -> Optional[Dict]:
    try:
        # ── Card-level: only the link is needed; everything else from deep scrape ──
        link_path = card_element.get_attribute('data-url')
        if not link_path:
            return None
        link = f"https://www.careerjet.co.ke{link_path}"

        title           = None
        company         = None
        location        = None
        employment_type = None
        category        = None
        posted_date     = None
        expiry_date     = None
        salary          = None
        description     = None
        requirements    = None
        education       = None
        experience      = None
        used_selenium   = False

        if config.get('deep_scrape', False) and driver:
            # ── 1. HTTP + JSON-LD (fast, no browser navigation) ───────────────
            html     = http_get_html(link)
            ld_items = extract_json_ld_jobs(html) if html else []
            ld       = _extract_from_json_ld(ld_items)

            title           = ld.get('title')
            company         = ld.get('company')
            location        = ld.get('location')
            employment_type = ld.get('employment_type')
            category        = ld.get('category')
            posted_date     = ld.get('posted_date')
            expiry_date     = ld.get('expiry_date')
            salary          = ld.get('salary')
            description     = ld.get('description')

            # ── 2. Selenium fallback if description is still thin ─────────────
            if not description or len(description) < _DETAIL_MIN_DESC_LEN:
                try:
                    driver.get(link)
                    try:
                        WebDriverWait(driver, _DETAIL_READY_TIMEOUT).until(
                            lambda d: d.execute_script("return document.readyState") == "complete"
                        )
                    except Exception:
                        pass
                    used_selenium = True

                    for c_sel in [
                        'section.content', '.job-description', 'div.description',
                        'div[class*="job-detail"]', 'div[class*="content"]',
                        '.job', '.content', 'article', 'main',
                    ]:
                        try:
                            text = driver.find_element(By.CSS_SELECTOR, c_sel).text.strip()
                            if len(text) > _DETAIL_MIN_DESC_LEN:
                                description = text
                                break
                        except Exception:
                            continue

                    if not description or len(description) < _DETAIL_MIN_DESC_LEN:
                        try:
                            body = driver.find_element(By.TAG_NAME, 'body').text.strip()
                            if len(body) > 200:
                                description = body[:5000]
                        except Exception:
                            pass

                    # Re-attempt JSON-LD from the rendered page source; also
                    # pick up any fields that weren't in the static HTML.
                    try:
                        ld2 = _extract_from_json_ld(
                            extract_json_ld_jobs(driver.page_source)
                        )
                        title           = title           or ld2.get('title')
                        company         = company         or ld2.get('company')
                        location        = location        or ld2.get('location')
                        employment_type = employment_type or ld2.get('employment_type')
                        category        = category        or ld2.get('category')
                        posted_date     = posted_date     or ld2.get('posted_date')
                        expiry_date     = expiry_date     or ld2.get('expiry_date')
                        salary          = salary          or ld2.get('salary')
                    except Exception:
                        pass

                    # Expiry date from plain text as last resort
                    if not expiry_date:
                        try:
                            body_text = driver.find_element(By.TAG_NAME, 'body').text
                            p_expiry = extract_expiry_date(body_text)
                            if p_expiry:
                                expiry_date = p_expiry.strftime('%Y-%m-%d')
                        except Exception:
                            pass

                    # Category from DOM when JSON-LD has no occupationalCategory
                    if not category:
                        for cat_sel in [
                            'a[href*="/jobs/"]', 'span.tag', 'li.tag',
                            'a[class*="category"]', 'span[class*="category"]',
                        ]:
                            try:
                                cat_text = driver.find_element(
                                    By.CSS_SELECTOR, cat_sel
                                ).text.strip()
                                if cat_text:
                                    category = cat_text
                                    break
                            except Exception:
                                continue

                except Exception as e:
                    log.error(f"Careerjet: Selenium fallback failed for {link}: {e}", exc_info=True)

            # ── 3. Text-based extractions from final description ──────────────
            if description:
                requirements = extract_requirements_section(description)
                if not salary:
                    salary = extract_salary(description)
                education  = extract_education_from_text(description)
                experience = extract_experience_from_text(description)

            education  = validate_extracted_field(education)
            experience = validate_extracted_field(experience)

            log.debug(
                "Careerjet [%s] title=%s company=%s loc=%s type=%s cat=%s "
                "sal=%s posted=%s expiry=%s",
                'Selenium' if used_selenium else 'HTTP',
                title, company, location, employment_type, category,
                salary, posted_date, expiry_date,
            )

            if used_selenium:
                try:
                    driver.back()
                    import time as _time
                    _time.sleep(0.3)
                except Exception:
                    pass

        if not title:
            log.debug("Careerjet: no title extracted from %s — skipping", link)
            return None

        return {
            'title':           title,
            'company':         company,
            'location':        location,
            'employment_type': employment_type,
            'category':        category,
            'salary':          salary,
            'education':       education,
            'experience':      experience,
            'requirements':    requirements,
            'posted_date':     posted_date,
            'expiry_date':     expiry_date,
            'description':     description or None,
            'application_url': link,
        }

    except Exception as e:
        log.error(f"Error parsing Careerjet card: {e}")
        return None
