from typing import Dict, List, Optional
from selenium.webdriver.common.by import By
from selenium.webdriver.support.ui import WebDriverWait
import re
import json
import logging

from core.base import (
    safe_find, normalize_employment_type,
    extract_salary, extract_education_from_text, extract_experience_from_text,
    extract_requirements_section, validate_extracted_field,
    http_get_html,
)
from core.date_utils import extract_expiry_date, extract_posted_date

log = logging.getLogger("scraper.brightermonday")

_DETAIL_READY_TIMEOUT = 8
_DETAIL_MIN_DESC_LEN  = 200

_LD_JSON_RE = re.compile(
    r'<script[^>]+type=["\']application/ld\+json["\'][^>]*>(.*?)</script>',
    re.DOTALL | re.IGNORECASE,
)

# Maps JSON-LD employmentType enum → human-readable string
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


def _months_to_experience_str(months: int) -> str:
    """Convert an integer month count into a readable experience string."""
    if months < 12:
        return f"{months} month{'s' if months != 1 else ''}"
    if months % 12 == 0:
        years = months // 12
        return f"{years} year{'s' if years != 1 else ''}"
    return f"{months / 12:.1f} years"


def _clean_description(raw: str) -> str:
    """Strip HTML tags and normalise whitespace."""
    return re.sub(r' {2,}', ' ',
        re.sub(r'\n{3,}', '\n\n',
            re.sub(r'<[^>]+>', '\n', raw).strip()
        )
    )


def _all_graph_nodes(html: str) -> List[dict]:
    """Return every node from every JSON-LD block in *html*.

    Unlike the shared ``extract_json_ld_jobs`` helper this returns ALL node
    types (JobPosting, Organization, WebPage, …) so that cross-references in
    BrighterMonday's ``@graph`` structure can be resolved.
    """
    nodes: List[dict] = []
    for m in _LD_JSON_RE.finditer(html):
        block = m.group(1).strip()
        if not block:
            continue
        try:
            data = json.loads(block)
        except Exception:
            continue
        items = data if isinstance(data, list) else [data]
        for item in items:
            if not isinstance(item, dict):
                continue
            graph = item.get('@graph')
            if graph:
                nodes.extend(n for n in graph if isinstance(n, dict))
            else:
                nodes.append(item)
    return nodes


def _extract_from_json_ld(nodes: list) -> dict:
    """Parse BrighterMonday's @graph-style JSON-LD and resolve cross-references.

    BrighterMonday embeds a full @graph with separate nodes for the JobPosting,
    the hiring Organization, and the platform — linked via @id references.
    This function builds an id→node map and resolves those references so every
    field can be read from a single flat dict.
    """
    # Build an @id → node map and locate the JobPosting node
    id_map: dict = {}
    job_node: Optional[dict] = None

    for item in nodes:
        node_id = item.get('@id')
        if node_id:
            id_map[node_id] = item
        if item.get('@type') == 'JobPosting' and job_node is None:
            job_node = item
        if item.get('@type') == 'PostalAddress':
            job_node['location'] = item

    if not job_node:
        return {}

    result: dict = {}

    # title
    if job_node.get('title'):
        result['title'] = job_node['title']

    # company — resolve via @id reference when hiringOrganization is a stub
    hiring_org = job_node.get('hiringOrganization', {})
    if isinstance(hiring_org, dict):
        if hiring_org.get('@id'):
            org_node = id_map.get(hiring_org['@id'], {})
            if org_node.get('name'):
                result['company'] = org_node['name']
        elif hiring_org.get('name'):
            result['company'] = hiring_org['name']

    # location — use addressLocality (city) from jobLocation.address
    location = job_node.get('location')
    if location:
        result['location'] = location.get('streetAddress', '').strip()

    # employment_type
    raw_et = job_node.get('employmentType')
    if raw_et:
        result['employment_type'] = _EMPLOYMENT_TYPE_MAP.get(
            raw_et.upper(), normalize_employment_type(raw_et)
        )

    # category — occupationalCategory preferred, industry as fallback
    cat = job_node.get('occupationalCategory') or job_node.get('industry')
    if cat:
        result['category'] = (cat if isinstance(cat, str) else ', '.join(cat)) + " (" + job_node.get('industry', '') + ")"

    # posted_date / expiry_date
    if job_node.get('datePosted'):
        result['posted_date'] = job_node['datePosted']
    if job_node.get('validThrough'):
        result['expiry_date'] = job_node['validThrough']

    # description
    raw_desc = job_node.get('description')
    if raw_desc:
        result['description'] = _clean_description(raw_desc)

    # education — structured credentialCategory
    edu_req = job_node.get('educationRequirements', {})
    if isinstance(edu_req, dict):
        cred = edu_req.get('credentialCategory')
        if cred:
            result['education'] = cred
    elif isinstance(edu_req, str) and edu_req:
        result['education'] = edu_req

    # experience — convert monthsOfExperience to a readable string
    exp_req = job_node.get('experienceRequirements', {})
    if isinstance(exp_req, dict):
        months = exp_req.get('monthsOfExperience')
        if months is not None:
            result['experience'] = _months_to_experience_str(int(months))
    elif isinstance(exp_req, str) and exp_req:
        result['experience'] = exp_req

    # salary
    base = job_node.get('baseSalary', {})
    if base:
        val      = base.get('value', {}) if isinstance(base, dict) else {}
        currency = base.get('currency', '')
        min_val  = val.get('minValue')
        max_val  = val.get('maxValue')
        unit     = val.get('unitText', '').lower()
        unit_lbl = {'month': '/month', 'year': '/year', 'hour': '/hour'}.get(unit, '')
        if min_val and max_val:
            result['salary'] = f"{currency} {int(min_val):,} - {int(max_val):,}{unit_lbl}".strip()
        elif min_val:
            result['salary'] = f"{currency} {int(min_val):,}{unit_lbl}".strip()
        elif max_val:
            result['salary'] = f"{currency} {int(max_val):,}{unit_lbl}".strip()

    return result


def _selenium_extract_labels(driver) -> Dict[str, Optional[str]]:
    """Scrape structured labels (Min Qualification / Experience Level) via XPath.

    Used as a Selenium fallback when these fields are absent from JSON-LD.
    """
    result = {'education': None, 'experience': None}
    label_map = {
        'Min Qualification:':  'education',
        'Experience Level:':   'experience',
        'Experience Length:':  '_exp_length',
    }
    for label_text, field in label_map.items():
        try:
            els = driver.find_elements(
                By.XPATH,
                f"//*[contains(normalize-space(text()), '{label_text}')]",
            )
            for el in els:
                txt = el.text.strip()
                val = txt.replace(label_text, '').strip()
                if not val:
                    try:
                        val = el.find_element(By.XPATH, 'following-sibling::*[1]').text.strip()
                    except Exception:
                        pass
                if val:
                    if field == '_exp_length':
                        if result['experience']:
                            result['experience'] = f"{result['experience']} ({val})"
                        else:
                            result['experience'] = val
                    else:
                        result[field] = val
                    break
        except Exception:
            pass

    # Fallback: info-cards layout used by some BrighterMonday page variants
    if not result['education'] or not result['experience']:
        try:
            for card in driver.find_elements(By.CSS_SELECTOR, 'div.flex.items-center.p-4'):
                txt = card.text.strip()
                if 'Min Qualification' in txt and not result['education']:
                    result['education'] = txt.replace('Min Qualification:', '').strip()
                elif 'Experience Level' in txt and not result['experience']:
                    result['experience'] = txt.replace('Experience Level:', '').strip()
                elif 'Experience Length' in txt:
                    length = txt.replace('Experience Length:', '').strip()
                    if not result['experience']:
                        result['experience'] = length
                    else:
                        result['experience'] = f"{result['experience']} ({length})"
        except Exception:
            pass

    return result


def _selenium_get_description(driver) -> str:
    """Fallback description extraction via Selenium when HTTP gives thin content."""
    for sel in [
        "div.mt-6", "div[class*='job-description']", "div[class*='description']",
        "section[class*='content']", "div.prose", "article",
        "div[class*='detail']", "div[class*='body']",
    ]:
        try:
            parts = [
                e.text.strip()
                for e in driver.find_elements(By.CSS_SELECTOR, sel)
                if e.text.strip() and len(e.text.strip()) > 30
            ]
            if parts:
                return "\n\n".join(parts)
        except Exception:
            continue
    return ""


def _is_featured_card(card_element) -> bool:
    """Return True if this card is a Featured / Promoted / Pinned listing.

    Featured cards are pinned to the top of results regardless of post date,
    so their (potentially old) dates must NOT trigger the consecutive-old stop.
    """
    _FEATURED_SELECTORS = [
        "span[class*='featured' i]", "span[class*='promoted' i]",
        "span[class*='sponsored' i]", "div[class*='featured' i]",
        "[data-featured]", "[data-promoted]",
    ]
    try:
        for sel in _FEATURED_SELECTORS:
            if card_element.find_elements("css selector", sel):
                return True
        for el in card_element.find_elements("css selector", "span, div, p"):
            if (el.text or "").strip().lower() in ("featured", "promoted", "sponsored", "pinned"):
                return True
    except Exception:
        pass
    return False


def parse_job_card(driver, card_element, config, selectors) -> Optional[Dict]:
    try:
        # ── Card-level: only link + featured flag; everything else from deep scrape ──
        is_featured = _is_featured_card(card_element)
        link        = safe_find(card_element, selectors.get('link', 'a[data-cy="listing-title-link"]'), 'href')

        if not link:
            return None

        title           = None
        company         = None
        location        = None
        employment_type = None
        category        = None
        posted_date     = None
        expiry_date     = None
        salary          = None
        description     = None
        education       = None
        experience      = None
        requirements    = None
        used_selenium   = False

        if config.get('deep_scrape', False) and driver:
            # ── 1. HTTP + JSON-LD (fast path) ─────────────────────────────────
            html  = http_get_html(link)
            ld    = _extract_from_json_ld(_all_graph_nodes(html) if html else [])

            title           = ld.get('title')
            company         = ld.get('company')
            location        = ld.get('location')
            employment_type = ld.get('employment_type')
            category        = ld.get('category')
            posted_date     = ld.get('posted_date')
            expiry_date     = ld.get('expiry_date')
            salary          = ld.get('salary')
            description     = ld.get('description')
            education       = ld.get('education')
            experience      = ld.get('experience')

            # ── 2. Selenium fallback if description is still thin ──────────────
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

                    # Re-attempt from rendered page (catches JS-injected data)
                    ld2 = _extract_from_json_ld(_all_graph_nodes(driver.page_source))
                    title           = title           or ld2.get('title')
                    company         = company         or ld2.get('company')
                    location        = location        or ld2.get('location')
                    employment_type = employment_type or ld2.get('employment_type')
                    category        = category        or ld2.get('category')
                    posted_date     = posted_date     or ld2.get('posted_date')
                    expiry_date     = expiry_date     or ld2.get('expiry_date')
                    salary          = salary          or ld2.get('salary')
                    education       = education       or ld2.get('education')
                    experience      = experience      or ld2.get('experience')

                    if not description or len(description) < _DETAIL_MIN_DESC_LEN:
                        description = ld2.get('description') or _selenium_get_description(driver)

                    # Structured label extraction as last resort for edu/exp
                    if not education or not experience:
                        labels     = _selenium_extract_labels(driver)
                        education  = education  or labels.get('education')
                        experience = experience or labels.get('experience')

                    # Expiry date from plain body text when JSON-LD had none
                    if not expiry_date:
                        try:
                            p_expiry = extract_expiry_date(
                                driver.find_element(By.TAG_NAME, 'body').text
                            )
                            if p_expiry:
                                expiry_date = p_expiry.strftime('%Y-%m-%d')
                        except Exception:
                            pass

                except Exception as e:
                    log.error(f"BrighterMonday: Selenium fallback failed for {link}: {e}", exc_info=True)

            # ── 3. Text-based extractions from final description ───────────────
            if description:
                requirements = extract_requirements_section(description)
                if not salary:
                    salary = extract_salary(description)
                if not education:
                    education = extract_education_from_text(description)
                if not experience:
                    experience = extract_experience_from_text(description)

            education  = validate_extracted_field(education)
            experience = validate_extracted_field(experience)

            # Compose requirements from structured labels when no block found
            if not requirements and (education or experience):
                req_parts = []
                if education:
                    req_parts.append(f"Min Qualification: {education}")
                if experience:
                    req_parts.append(f"Experience Level: {experience}")
                requirements = "\n".join(req_parts)

            # Normalise posted_date to YYYY-MM-DD
            if posted_date:
                parsed = extract_posted_date(str(posted_date))
                if parsed:
                    posted_date = parsed.strftime('%Y-%m-%d')

            log.debug(
                "BrighterMonday [%s] title=%s company=%s loc=%s type=%s cat=%s "
                "edu=%s exp=%s posted=%s expiry=%s",
                'Selenium' if used_selenium else 'HTTP',
                title, company, location, employment_type, category,
                education, experience, posted_date, expiry_date,
            )

            if used_selenium:
                try:
                    driver.back()
                    import time as _time
                    _time.sleep(0.3)
                except Exception:
                    pass

        if not title:
            log.debug("BrighterMonday: no title extracted from %s — skipping", link)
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
        log.error(f"Error parsing BrighterMonday card: {e}")
        return None
