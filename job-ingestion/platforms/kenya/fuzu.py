
from typing import Dict, Optional
from selenium.webdriver.common.by import By
from selenium.webdriver.support.ui import WebDriverWait
import time
import random
import logging
import json
import re

from core.base import (
    safe_find, normalize_employment_type,
    extract_salary, extract_education_from_text, extract_experience_from_text,
    extract_requirements_section, validate_extracted_field,
    wait_for_jobs as _base_wait_for_jobs,
    http_get_html,
)
from core.date_utils import extract_expiry_date, extract_posted_date

log = logging.getLogger("scraper.fuzu")
_DETAIL_READY_TIMEOUT = 10
_DETAIL_MIN_DESC_LEN = 200
_last_seen_job_id: Optional[str] = None
_LD_JSON_RE = re.compile(
    r'<script[^>]+type=["\']application/ld\+json["\'][^>]*>(.*?)</script>',
    re.DOTALL | re.IGNORECASE,
)


# ── Fuzu-specific helpers ────────────────────────────────────────────────────

def _check_cloudflare(driver, timeout: int = 20) -> bool:
    if not driver:
        return False
    try:
        challenge_markers = [
            "Just a moment",
            "www.fuzu.com needs to review",
            "Verify you are human",
            "Checking your browser",
            "Enable JavaScript and cookies"
        ]

        def is_challenged():
            try:
                title = driver.title
                page_source = driver.page_source
                return any(marker in title or marker in page_source for marker in challenge_markers)
            except Exception:
                return False

        if is_challenged():
            log.info("Cloudflare/Bot detection challenge detected. Waiting for bypass...")
            start_time = time.time()
            while time.time() - start_time < timeout:
                if not is_challenged():
                    log.info("Challenge cleared.")
                    time.sleep(2)
                    return True
                time.sleep(2)
            log.warning("Challenge did not clear within timeout.")
            return False
        return True
    except Exception as e:
        log.debug(f"Error checking for challenge: {e}")
        return False


def _robust_scroll(driver, attempts: int = 5, pause: float = 1.0):
    try:
        for i in range(attempts):
            driver.execute_script("const el = document.querySelector('section.job-list'); if(el) el.scrollTop += 1000;")
            time.sleep(pause)
    except Exception:
        driver.execute_script("window.scrollTo(0, document.body.scrollHeight);")
        time.sleep(0.5)


def fuzu_wait_for_jobs(driver, config=None):
    """Custom wait: handle Cloudflare challenge & popups before standard wait."""
    wait_selector = (config or {}).get('wait_selector')
    wait_time = (config or {}).get('wait_time', 10)
    platform_name = (config or {}).get('name', 'Fuzu')

    try:
        _check_cloudflare(driver, timeout=20)
        time.sleep(random.uniform(1.5, 3.0))

        try:
            modal_selectors = [
                "img.sc-iQKALj",
                "div.modal-content button.close",
                "img[src*='close']",
                "div[role='dialog'] img"
            ]
            for sel in modal_selectors:
                close_buttons = driver.find_elements(By.CSS_SELECTOR, sel)
                if close_buttons and close_buttons[0].is_displayed():
                    driver.execute_script("arguments[0].click();", close_buttons[0])
                    log.info("Dismissed Fuzu popup modal")
                    time.sleep(random.uniform(1.0, 2.0))
                    break
        except Exception:
            pass

        if "Just a moment" in driver.title or "www.fuzu.com needs to review" in driver.page_source:
            log.error("Fuzu is still blocked by Cloudflare. Aborting scrape to avoid wasting time.")
            raise Exception("Cloudflare challenge not cleared - Fuzu scraping aborted")

        _base_wait_for_jobs(driver, wait_selector, wait_time, platform_name)

    except Exception as e:
        log.warning(f"Error handling Fuzu popup/wait: {e}")
        if "Cloudflare challenge not cleared" in str(e):
            raise
        _base_wait_for_jobs(driver, wait_selector, wait_time, platform_name)


def fuzu_try_load_more(driver) -> bool:
    """Navigate to the next Fuzu page using cursor-based URL pagination.

    Uses ``_last_seen_job_id`` (set by ``parse_job_card`` from JSON-LD
    ``identifier.value``) as the cursor for the next page.
    """
    global _last_seen_job_id
    from urllib.parse import urlparse, parse_qs, urlencode, urlunparse

    if not _last_seen_job_id:
        log.warning("Fuzu: no job_id captured from deep scrape — stopping pagination.")
        return False

    parsed = urlparse(driver.current_url)
    params = parse_qs(parsed.query, keep_blank_values=True)
    current_page = int(params.get('page', ['1'])[0])
    next_page = current_page + 1

    params['filters[job_id]'] = [_last_seen_job_id]
    params['page'] = [str(next_page)]
    raw_query = urlencode(params, doseq=True).replace('%5B', '[').replace('%5D', ']')
    next_url = urlunparse(parsed._replace(query=raw_query))

    log.info("Fuzu: navigating to page %d (cursor job_id=%s)", next_page, _last_seen_job_id)
    driver.get(next_url)
    time.sleep(2.0)

    _check_cloudflare(driver, timeout=15)
    time.sleep(random.uniform(1.0, 2.0))

    from selenium.webdriver.common.by import By as _By
    new_cards = driver.find_elements(_By.CSS_SELECTOR, 'a.b2c-card')
    if new_cards:
        log.info("Fuzu: page %d loaded with %d cards", next_page, len(new_cards))
        return True

    log.info("Fuzu: page %d returned 0 cards — stopping.", next_page)
    return False


def fuzu_trigger_lazy(driver):
    pass


# ── parse_job_card ───────────────────────────────────────────────────────────

def _clean_description(raw: str) -> str:
    return re.sub(
        r" {2,}",
        " ",
        re.sub(r"\n{3,}", "\n\n", re.sub(r"<[^>]+>", "\n", raw).strip()),
    )


def _extract_jobposting_jsonld(html: str) -> Dict:
    if not html:
        return {}

    for m in _LD_JSON_RE.finditer(html):
        block = m.group(1).strip()
        if not block:
            continue

        try:
            data = json.loads(block)
        except Exception:
            continue

        nodes = data if isinstance(data, list) else [data]
        for node in nodes:
            if not isinstance(node, dict):
                continue

            graph = node.get("@graph")
            graph_nodes = graph if isinstance(graph, list) else [node]
            for gnode in graph_nodes:
                if not isinstance(gnode, dict):
                    continue
                node_type = gnode.get("@type")
                if isinstance(node_type, list):
                    is_job = "JobPosting" in node_type
                else:
                    is_job = node_type == "JobPosting"
                if is_job:
                    return gnode
    return {}


def _months_to_experience_str(months: int) -> str:
    if months < 12:
        return f"{months} month{'s' if months != 1 else ''}"
    if months % 12 == 0:
        years = months // 12
        return f"{years} year{'s' if years != 1 else ''}"
    return f"{months / 12:.1f} years"


def _extract_from_jobposting(job_node: Dict) -> Dict:
    if not job_node:
        return {}

    result: Dict = {}
    result["title"] = job_node.get("title")

    hiring_org = job_node.get("hiringOrganization")
    if isinstance(hiring_org, dict):
        result["company"] = hiring_org.get("name")
    elif isinstance(hiring_org, str):
        result["company"] = hiring_org

    job_location = job_node.get("jobLocation")
    if isinstance(job_location, list) and job_location:
        job_location = job_location[0]
    if isinstance(job_location, dict):
        addr = job_location.get("address")
        if isinstance(addr, dict):
            result["location"] = (
                addr.get("addressLocality")
                or addr.get("streetAddress")
                or addr.get("addressCountry")
            )
        elif isinstance(addr, str):
            result["location"] = addr

    raw_et = job_node.get("employmentType")
    if isinstance(raw_et, list) and raw_et:
        raw_et = raw_et[0]
    if raw_et:
        result["employment_type"] = normalize_employment_type(str(raw_et))

    category = job_node.get("occupationalCategory") or job_node.get("industry")
    if isinstance(category, list):
        category = ", ".join([str(x) for x in category if x])
    if category:
        result["category"] = str(category)

    result["posted_date"] = job_node.get("datePosted")
    result["expiry_date"] = job_node.get("validThrough")

    raw_desc = job_node.get("description")
    if raw_desc:
        result["description"] = _clean_description(str(raw_desc))

    edu_req = job_node.get("educationRequirements")
    if isinstance(edu_req, list) and edu_req:
        edu_req = edu_req[0]
    if isinstance(edu_req, dict):
        result["education"] = (
            edu_req.get("credentialCategory")
            or edu_req.get("name")
            or edu_req.get("description")
        )
    elif isinstance(edu_req, str):
        result["education"] = edu_req

    exp_req = job_node.get("experienceRequirements")
    if isinstance(exp_req, dict):
        months = exp_req.get("monthsOfExperience")
        if months is not None:
            try:
                result["experience"] = _months_to_experience_str(int(months))
            except Exception:
                result["experience"] = str(months)
        elif exp_req.get("description"):
            result["experience"] = exp_req["description"]
    elif isinstance(exp_req, str):
        result["experience"] = exp_req

    base_salary = job_node.get("baseSalary")
    if isinstance(base_salary, dict):
        salary_value = base_salary.get("value")
        currency = base_salary.get("currency", "")
        if isinstance(salary_value, dict):
            min_val = salary_value.get("minValue")
            max_val = salary_value.get("maxValue")
            unit = str(salary_value.get("unitText", "")).lower()
            unit_lbl = {"month": "/month", "year": "/year", "hour": "/hour"}.get(unit, "")
            if min_val and max_val:
                result["salary"] = f"{currency} {int(min_val):,} - {int(max_val):,}{unit_lbl}".strip()
            elif min_val:
                result["salary"] = f"{currency} {int(min_val):,}{unit_lbl}".strip()
            elif max_val:
                result["salary"] = f"{currency} {int(max_val):,}{unit_lbl}".strip()
        elif isinstance(salary_value, (str, int, float)):
            result["salary"] = f"{currency} {salary_value}".strip()
    elif isinstance(base_salary, (str, int, float)):
        result["salary"] = str(base_salary)

    responsibilities = job_node.get("responsibilities")
    skills = job_node.get("skills")
    req_parts = []
    if responsibilities and isinstance(responsibilities, str):
        req_parts.append(responsibilities.strip())
    if skills and isinstance(skills, str):
        req_parts.append(f"Skills: {skills.strip()}")
    if req_parts:
        result["requirements"] = "\n\n".join(req_parts)

    return result

def parse_job_card(driver, card_element, config, selectors) -> Optional[Dict]:
    if driver:
        driver.implicitly_wait(0)

    try:
        link = safe_find(card_element, selectors.get('link', 'self'), 'href')
        if not link:
            link = card_element.get_attribute('href')
        if not link:
            return None

        title = None
        company = None
        location = None
        employment_type_detail = None
        category = None
        salary = None
        education = None
        experience = None
        requirements = None
        posted_date = None
        expiry_date = None
        full_description = None

        if not config.get('deep_scrape', False):
            log.debug("Fuzu deep_scrape disabled; skipping card because field extraction is deep-only.")
            return None

        if driver:
            try:
                global _last_seen_job_id
                html = http_get_html(link)
                raw_ld = _extract_jobposting_jsonld(html) if html else {}
                ld = _extract_from_jobposting(raw_ld)

                ident = raw_ld.get("identifier")
                if isinstance(ident, dict):
                    jid = ident.get("value")
                elif isinstance(ident, (str, int)):
                    jid = ident
                else:
                    jid = None
                if jid:
                    _last_seen_job_id = str(jid)

                title = ld.get("title")
                company = ld.get("company")
                location = ld.get("location")
                employment_type_detail = ld.get("employment_type")
                category = ld.get("category")
                salary = ld.get("salary")
                education = ld.get("education")
                experience = ld.get("experience")
                requirements = ld.get("requirements")
                posted_date = ld.get("posted_date")
                expiry_date = ld.get("expiry_date")
                full_description = ld.get("description")

                if not full_description or len(full_description) < _DETAIL_MIN_DESC_LEN:
                    driver.get(link)
                    try:
                        WebDriverWait(driver, _DETAIL_READY_TIMEOUT).until(
                            lambda d: d.execute_script("return document.readyState") == "complete"
                        )
                    except Exception:
                        pass
                    _check_cloudflare(driver, timeout=30)

                    raw_ld2 = _extract_jobposting_jsonld(driver.page_source)
                    ld2 = _extract_from_jobposting(raw_ld2)
                    ident2 = raw_ld2.get("identifier")
                    if isinstance(ident2, dict):
                        jid2 = ident2.get("value")
                    elif isinstance(ident2, (str, int)):
                        jid2 = ident2
                    else:
                        jid2 = None
                    if jid2:
                        _last_seen_job_id = str(jid2)
                    title = title or ld2.get("title")
                    company = company or ld2.get("company")
                    location = location or ld2.get("location")
                    employment_type_detail = employment_type_detail or ld2.get("employment_type")
                    category = category or ld2.get("category")
                    salary = salary or ld2.get("salary")
                    education = education or ld2.get("education")
                    experience = experience or ld2.get("experience")
                    requirements = requirements or ld2.get("requirements")
                    posted_date = posted_date or ld2.get("posted_date")
                    expiry_date = expiry_date or ld2.get("expiry_date")
                    full_description = full_description or ld2.get("description")

                    body_text = ""
                    try:
                        body_text = driver.find_element(By.TAG_NAME, "body").text
                    except Exception:
                        body_text = ""

                    if not full_description:
                        full_description = body_text

                    if body_text:
                        if not salary:
                            salary = extract_salary(body_text)
                        if not education:
                            education = extract_education_from_text(body_text)
                        if not experience:
                            experience = extract_experience_from_text(body_text)
                        if not requirements:
                            requirements = extract_requirements_section(body_text)
                        if not expiry_date:
                            p_expiry = extract_expiry_date(body_text)
                            if p_expiry:
                                expiry_date = p_expiry.strftime("%Y-%m-%d")
                        if not posted_date:
                            p_posted = extract_posted_date(body_text)
                            if p_posted:
                                posted_date = p_posted.strftime("%Y-%m-%d")

            except Exception as deep_err:
                log.debug(f"Fuzu: Deep scrape failed: {deep_err}")
            finally:
                if link and driver.current_url != config.get('url'):
                    try:
                        driver.back()
                        time.sleep(1.5)
                    except Exception:
                        pass

        education = validate_extracted_field(education)
        experience = validate_extracted_field(experience)

        if posted_date:
            parsed = extract_posted_date(str(posted_date))
            if parsed:
                posted_date = parsed.strftime("%Y-%m-%d")

        if not title:
            return None

        return {
            'title': title,
            'company': company,
            'location': location,
            'employment_type': normalize_employment_type(employment_type_detail),
            'category': category,
            'salary': salary,
            'education': education,
            'experience': experience,
            'requirements': requirements,
            'posted_date': posted_date,
            'expiry_date': expiry_date,
            'description': full_description or None,
            'application_url': link,
        }

    except Exception as e:
        log.error(f"Error parsing Fuzu card: {str(e)}")
        return None
    finally:
        if driver:
            driver.implicitly_wait(5)
