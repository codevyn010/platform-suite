from typing import Dict, Optional
from selenium.webdriver.common.by import By
from selenium.webdriver.support.ui import WebDriverWait
from selenium.webdriver.support import expected_conditions as EC
import time
import logging
import re
import html as _html_mod

from core.base import (
    normalize_employment_type,
    extract_salary, extract_education_from_text, extract_experience_from_text,
    extract_requirements_section, validate_extracted_field,
    http_get_html, extract_json_ld_jobs,
)
from core.date_utils import extract_date_from_text, extract_expiry_date, extract_posted_date

log = logging.getLogger("scraper.jobwebkenya")

_DETAIL_READY_TIMEOUT = 8
_DETAIL_MIN_DESC_LEN  = 100

_EMPLOYMENT_TYPE_MAP = {
    'FULL_TIME':  'Full-time',
    'PART_TIME':  'Part-time',
    'CONTRACTOR': 'Contract',
    'TEMPORARY':  'Temporary',
    'INTERN':     'Internship',
    'VOLUNTEER':  'Volunteer',
    'PER_DIEM':   'Per Diem',
    'OTHER':      'Other',
}


def _html_to_text(html: str) -> str:
    """Strip tags and decode entities from an HTML string."""
    text = _html_mod.unescape(re.sub(r'<[^>]+>', '\n', html))
    text = re.sub(r'\n{3,}', '\n\n', text).strip()
    return text[:5000]


def _months_to_experience_str(months: int) -> str:
    if months < 12:
        return f"{months} month{'s' if months != 1 else ''}"
    if months % 12 == 0:
        years = months // 12
        return f"{years} year{'s' if years != 1 else ''}"
    return f"{months / 12:.1f} years"


def _extract_from_jobposting(job_node: Dict) -> Dict:
    """Map a raw JobPosting JSON-LD node to scraper output fields."""
    if not job_node:
        return {}

    result: Dict = {}

    result['title'] = job_node.get('title') or job_node.get('name')

    hiring_org = job_node.get('hiringOrganization')
    if isinstance(hiring_org, dict):
        result['company'] = hiring_org.get('name')
    elif isinstance(hiring_org, str):
        result['company'] = hiring_org

    job_location = job_node.get('jobLocation')
    if isinstance(job_location, list) and job_location:
        job_location = job_location[0]
    if isinstance(job_location, dict):
        addr = job_location.get('address')
        if isinstance(addr, dict):
            result['location'] = (
                addr.get('addressLocality')
                or addr.get('streetAddress')
                or addr.get('addressRegion')
                or addr.get('addressCountry')
            )
        elif isinstance(addr, str):
            result['location'] = addr

    raw_et = job_node.get('employmentType')
    if isinstance(raw_et, list) and raw_et:
        raw_et = raw_et[0]
    if raw_et:
        raw_et_str = str(raw_et).upper()
        result['employment_type'] = _EMPLOYMENT_TYPE_MAP.get(
            raw_et_str, normalize_employment_type(str(raw_et))
        )

    cat = job_node.get('occupationalCategory') or job_node.get('industry')
    if isinstance(cat, list):
        cat = ', '.join(str(x) for x in cat if x)
    if cat:
        result['category'] = str(cat)

    result['posted_date'] = job_node.get('datePosted')
    result['expiry_date'] = job_node.get('validThrough')

    raw_desc = job_node.get('description')
    if raw_desc:
        result['description'] = _html_to_text(str(raw_desc))

    edu_req = job_node.get('educationRequirements')
    if isinstance(edu_req, list) and edu_req:
        edu_req = edu_req[0]
    if isinstance(edu_req, dict):
        result['education'] = (
            edu_req.get('credentialCategory')
            or edu_req.get('name')
            or edu_req.get('description')
        )
    elif isinstance(edu_req, str):
        result['education'] = edu_req

    exp_req = job_node.get('experienceRequirements')
    if isinstance(exp_req, dict):
        months = exp_req.get('monthsOfExperience')
        if months is not None:
            try:
                result['experience'] = _months_to_experience_str(int(months))
            except Exception:
                result['experience'] = str(months)
        elif exp_req.get('description'):
            result['experience'] = exp_req['description']
    elif isinstance(exp_req, str):
        result['experience'] = exp_req

    base_salary = job_node.get('baseSalary')
    if isinstance(base_salary, dict):
        sal_val = base_salary.get('value')
        currency = base_salary.get('currency', '')
        if isinstance(sal_val, dict):
            min_v = sal_val.get('minValue')
            max_v = sal_val.get('maxValue')
            unit  = str(sal_val.get('unitText', '')).lower()
            unit_lbl = {'month': '/month', 'year': '/year', 'hour': '/hour'}.get(unit, '')
            if min_v and max_v:
                result['salary'] = f"{currency} {int(min_v):,} - {int(max_v):,}{unit_lbl}".strip()
            elif min_v:
                result['salary'] = f"{currency} {int(min_v):,}{unit_lbl}".strip()
            elif max_v:
                result['salary'] = f"{currency} {int(max_v):,}{unit_lbl}".strip()
        elif isinstance(sal_val, (str, int, float)):
            result['salary'] = f"{currency} {sal_val}".strip()
    elif isinstance(base_salary, (str, int, float)):
        result['salary'] = str(base_salary)

    return result


def parse_job_card(driver, card_element, config, selectors) -> Optional[Dict]:
    try:
        # ── Card-level: only link; all other fields from deep scrape ──────────
        link = None
        link_sel = selectors.get('link', '')
        if link_sel and link_sel != 'self':
            try:
                link_el = card_element.find_element(By.CSS_SELECTOR, link_sel.split('@')[0].strip())
                link = link_el.get_attribute('href')
            except Exception:
                pass
        if not link:
            try:
                link = card_element.get_attribute('href')
            except Exception:
                pass
        if not link:
            return None

        title           = None
        company         = None
        location        = None
        employment_type = None
        category        = None
        salary          = None
        education       = None
        experience      = None
        requirements    = None
        posted_date     = None
        expiry_date     = None
        description     = None
        used_selenium   = False

        if config.get('deep_scrape', False) and driver:
            # ── 1. HTTP + JSON-LD (fast path) ─────────────────────────────────
            html    = http_get_html(link)
            ld_list = extract_json_ld_jobs(html) if html else []
            ld      = _extract_from_jobposting(ld_list[0]) if ld_list else {}

            title           = ld.get('title')
            company         = ld.get('company')
            location        = ld.get('location')
            employment_type = ld.get('employment_type')
            category        = ld.get('category')
            salary          = ld.get('salary')
            education       = ld.get('education')
            experience      = ld.get('experience')
            requirements    = ld.get('requirements')
            posted_date     = ld.get('posted_date')
            expiry_date     = ld.get('expiry_date')
            description     = ld.get('description')

            # ── 2. Parse body HTML when JSON-LD description is thin ───────────
            if html and (not description or len(description) < _DETAIL_MIN_DESC_LEN):
                body_m = re.search(
                    r'<(?:div|section)[^>]+class=["\'][^"\']*(?:job_description|section_content|mainContent)[^"\']*["\'][^>]*>(.*?)</(?:div|section)>',
                    html, re.DOTALL | re.IGNORECASE,
                )
                if body_m:
                    description = _html_to_text(body_m.group(1))

            # ── 3. Selenium fallback when content is still thin ───────────────
            if not description or len(description) < _DETAIL_MIN_DESC_LEN:
                try:
                    driver.get(link)
                    try:
                        WebDriverWait(driver, _DETAIL_READY_TIMEOUT).until(
                            EC.presence_of_element_located((By.CSS_SELECTOR,
                                'div.job_description, div.section_content, #mainContent'))
                        )
                        time.sleep(0.3)
                    except Exception:
                        time.sleep(0.5)

                    used_selenium = True

                    # Re-attempt JSON-LD from the rendered page
                    ld2_list = extract_json_ld_jobs(driver.page_source)
                    ld2      = _extract_from_jobposting(ld2_list[0]) if ld2_list else {}
                    title           = title           or ld2.get('title')
                    company         = company         or ld2.get('company')
                    location        = location        or ld2.get('location')
                    employment_type = employment_type or ld2.get('employment_type')
                    category        = category        or ld2.get('category')
                    salary          = salary          or ld2.get('salary')
                    education       = education       or ld2.get('education')
                    experience      = experience      or ld2.get('experience')
                    requirements    = requirements    or ld2.get('requirements')
                    posted_date     = posted_date     or ld2.get('posted_date')
                    expiry_date     = expiry_date     or ld2.get('expiry_date')

                    if not description or len(description) < _DETAIL_MIN_DESC_LEN:
                        sel_desc = (
                            'div.job_description, div.section_content, #mainContent'
                        )
                        try:
                            desc_el = driver.find_element(By.CSS_SELECTOR, sel_desc)
                            description = ld2.get('description') or desc_el.text.strip()
                        except Exception:
                            pass

                    if not description or len(description) < _DETAIL_MIN_DESC_LEN:
                        try:
                            body_text = driver.find_element(By.TAG_NAME, 'body').text.strip()
                            if len(body_text) > 200:
                                description = body_text[:5000]
                        except Exception:
                            pass

                    # Dates from rendered body text
                    try:
                        full_text = driver.find_element(By.TAG_NAME, 'body').text
                        if not posted_date:
                            try:
                                posted_el = driver.find_element(
                                    By.CSS_SELECTOR, '.post-date, .job-date, .posted-date'
                                )
                                p_date = extract_date_from_text(posted_el.text.replace('/', ' '))
                                if p_date:
                                    posted_date = p_date.strftime('%Y-%m-%d')
                            except Exception:
                                pass
                        if not expiry_date:
                            p_expiry = extract_expiry_date(full_text)
                            if p_expiry:
                                expiry_date = p_expiry.strftime('%Y-%m-%d')
                        if not posted_date:
                            p_posted = extract_posted_date(full_text)
                            if p_posted:
                                posted_date = p_posted.strftime('%Y-%m-%d')
                    except Exception:
                        pass

                except Exception as e:
                    log.error(f"JobWebKenya: Selenium fallback failed for {link}: {e}")

            # ── 4. Text extractions from final description ────────────────────
            if description:
                if not requirements:
                    requirements = extract_requirements_section(description)
                if not salary:
                    salary = extract_salary(description)
                if not education:
                    education = extract_education_from_text(description)
                if not experience:
                    experience = extract_experience_from_text(description)

            education  = validate_extracted_field(education)
            experience = validate_extracted_field(experience)

            # Normalise posted_date to YYYY-MM-DD
            if posted_date:
                parsed = extract_posted_date(str(posted_date))
                if parsed:
                    posted_date = parsed.strftime('%Y-%m-%d')

            log.debug(
                "JobWebKenya [%s] title=%s company=%s loc=%s type=%s cat=%s "
                "edu=%s exp=%s posted=%s expiry=%s",
                'Selenium' if used_selenium else 'HTTP',
                title, company, location, employment_type, category,
                education, experience, posted_date, expiry_date,
            )

            if used_selenium:
                try:
                    driver.back()
                    time.sleep(0.3)
                except Exception:
                    pass

        if not title:
            log.debug("JobWebKenya: no title extracted from %s — skipping", link)
            return None

        # Strip leading "Job Description" prefix when present
        if description and description.lower().startswith('job description'):
            description = description[15:].strip()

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
        log.error(f"Error parsing JobWebKenya job card: {e}")
        return None
