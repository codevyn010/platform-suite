from typing import Dict, Optional, List, Set, Callable
from datetime import datetime, timezone, date as _date
from selenium.webdriver.common.by import By
from selenium.webdriver.support.ui import WebDriverWait
from selenium.common.exceptions import StaleElementReferenceException, TimeoutException
import time
import re
import json
import html
import logging

from core.base import (
    init_driver, quit_driver,
    safe_find, safe_find_all,
    normalize_employment_type, extract_salary,
    extract_education_from_text, extract_experience_from_text,
    extract_requirements_section,
    compute_fingerprint, normalize_title, normalize_company,
    normalize_location, wait_for_jobs, trigger_lazy_loading, try_load_more,
    validate_extracted_field, normalize_job_dates,
    http_get_html, extract_json_ld_jobs,
    is_non_job_posting,
)
from core.date_utils import extract_expiry_date

_DETAIL_MIN_DESC_LEN = 150   # characters; below this, HTTP result is considered thin

log = logging.getLogger("scraper.gozambia")

# Descriptions starting with these strings are broken HTTP fetches (raw HTML stored).
_BROKEN_DESC_RE = re.compile(
    r'^\s*(\{.*?"@context"|window\.\$jBoard|<!DOCTYPE|<html)',
    re.IGNORECASE,
)


def _detect_total_pages(driver) -> Optional[int]:
    """Try to detect total page count from pagination links (e.g. a[href*='page='])."""
    try:
        numbers = []
        for el in driver.find_elements(By.CSS_SELECTOR, 'a[href*="page="]'):
            try:
                href = el.get_attribute("href") or ""
                m = re.search(r'[?&]page=(\d+)', href)
                if m:
                    numbers.append(int(m.group(1)))
            except Exception:
                continue
        return max(numbers) if numbers else None
    except Exception:
        return None


def _extract_card_data(card_element, config, selectors, active_category=None):
    try:
        title = safe_find(card_element, 'h3')
        if not title:
            return None

        company = safe_find(card_element, 'a[href*="/companies/"]')

        employment_type = None
        for et in ['full-time', 'part-time', 'contract', 'internship',
                    'temporary', 'consultancy', 'volunteer']:
            val = safe_find(card_element, f'a[href*="/jobs/{et}"]')
            if val:
                employment_type = val
                break

        location = safe_find(card_element, 'a[href*="/jobs/in-"]')
        if not location:
            card_text = card_element.text or ''
            loc_match = re.search(
                r'•\s*(?:Full-time|Part-time|Contract|Internship|Temporary|Consultancy|Volunteer)'
                r'\s*•\s*(.+?)\s*•\s*\d+[hdwmy]\s*ago',
                card_text, re.IGNORECASE,
            )
            if loc_match:
                location = loc_match.group(1).strip()

        posted_date = None
        card_text = card_element.text or ''
        date_match = re.search(r'(\d+[hdwmy])\s*ago', card_text, re.IGNORECASE)
        if date_match:
            posted_date = date_match.group(0)

        salary = extract_salary(card_text)

        tags = []
        tag_links = safe_find_all(card_element, 'a[href*="/jobs/"]')
        skip_patterns = [
            '/apply', '/in-', '/full-time', '/part-time', '/contract',
            '/internship', '/temporary', '/consultancy', '/volunteer',
        ]
        for tag_link in tag_links:
            try:
                href = tag_link.get_attribute('href') or ''
                tag_text = tag_link.text.strip()
                if any(s in href for s in skip_patterns):
                    continue
                if re.search(r'/jobs/\d+-', href):
                    continue
                if tag_text and len(tag_text) < 80:
                    tags.append(tag_text)
            except StaleElementReferenceException:
                continue

        detail_url = None
        all_links = safe_find_all(card_element, 'a')
        for a in all_links:
            try:
                href = a.get_attribute('href') or ''
                if re.search(r'/jobs/\d+-', href):
                    detail_url = href
                    break
            except StaleElementReferenceException:
                continue

        apply_url = safe_find(card_element, 'a[href*="/apply"]', 'href')
        application_url = detail_url or apply_url
        if application_url and not application_url.startswith('http'):
            application_url = f"https://gozambiajobs.com{application_url}"

        detail_full_url = None
        if detail_url:
            detail_full_url = detail_url if detail_url.startswith('http') else f"https://gozambiajobs.com{detail_url}"

        category = ', '.join(tags[:3]) if tags else None
        if not category and active_category:
            category = active_category.replace('-', ' ').title()

        return {
            'title': title,
            'company': company,
            'location': location,
            'employment_type': employment_type,
            'salary': salary,
            'posted_date': posted_date,
            'category': category,
            'application_url': application_url,
            '_detail_url': detail_full_url,
        }
    except Exception as e:
        log.debug(f"Error extracting card data: {e}")
        return None


def _parse_job_posting_ld(item: Dict) -> Dict:
    """Extract structured fields from a single JobPosting JSON-LD dict."""
    result: Dict = {}
    if item.get('datePosted'):
        result['posted_date'] = item['datePosted']
    if item.get('validThrough'):
        result['expiry_date'] = item['validThrough']
    if item.get('employmentType'):
        emp_type = item['employmentType']
        if isinstance(emp_type, list):
            emp_type = emp_type[0] if emp_type else None
        if emp_type:
            result['employment_type'] = normalize_employment_type(emp_type)
    org = item.get('hiringOrganization', {})
    if isinstance(org, dict) and org.get('name'):
        result['company'] = org['name']
    loc = item.get('jobLocation', {})
    if isinstance(loc, dict):
        addr = loc.get('address', {})
        if isinstance(addr, dict):
            parts = [addr.get('addressLocality'), addr.get('addressRegion'), addr.get('addressCountry')]
            loc_str = ', '.join(p for p in parts if p)
            if loc_str:
                result['location'] = loc_str
    salary_data = item.get('baseSalary')
    if salary_data and isinstance(salary_data, dict):
        currency = salary_data.get('currency', 'ZMW')
        val = salary_data.get('value', {})
        if isinstance(val, dict):
            min_v = val.get('minValue')
            max_v = val.get('maxValue')
            if min_v and max_v:
                result['salary'] = f"{currency} {min_v} - {max_v}"
            elif min_v:
                result['salary'] = f"{currency} {min_v}"
        elif val:
            result['salary'] = f"{currency} {val}"
    if item.get('description'):
        raw = item['description']
        clean = re.sub(r'<[^>]+>', '\n', raw)
        clean = re.sub(r'\n{3,}', '\n\n', clean).strip()
        clean = re.sub(r' {2,}', ' ', clean)
        clean = html.unescape(clean)
        result['description'] = clean
    return result


def _enrich_from_description(result: Dict) -> None:
    """Fill requirements/education/experience/salary/expiry from description text in-place."""
    desc = result.get('description') or ''
    if not desc:
        return
    if not result.get('requirements'):
        result['requirements'] = extract_requirements_section(desc)
    if not result.get('education'):
        result['education'] = validate_extracted_field(extract_education_from_text(desc))
    if not result.get('experience'):
        result['experience'] = validate_extracted_field(extract_experience_from_text(desc))
    if not result.get('salary'):
        result['salary'] = extract_salary(desc)
    if not result.get('expiry_date'):
        expiry_dt = extract_expiry_date(desc)
        if expiry_dt:
            result['expiry_date'] = expiry_dt.date().isoformat()


def _scrape_detail_http(url: str) -> Dict:
    """Fetch a GoZambiaJobs detail page via HTTP and parse JSON-LD.

    Returns a partial result dict (empty if fetch fails or content is thin).
    No browser navigation — the listing page stays loaded.
    """
    result: Dict = {
        'description': None, 'requirements': None,
        'education': None, 'experience': None,
        'salary': None, 'expiry_date': None, 'posted_date': None,
        'employment_type': None, 'location': None, 'company': None,
    }
    html_text = http_get_html(url)
    if not html_text:
        return result

    ld_items = extract_json_ld_jobs(html_text)
    for item in ld_items:
        parsed = _parse_job_posting_ld(item)
        for k, v in parsed.items():
            if v and not result.get(k):
                result[k] = v

    # Body text fallback if JSON-LD gave no description
    if not result.get('description') or len(result.get('description', '')) < 50:
        body_text = re.sub(r'<[^>]+>', '\n', html_text)
        body_text = re.sub(r'\n{3,}', '\n\n', html.unescape(body_text)).strip()
        if 'Apply for this job' in body_text:
            body_text = body_text.split('Apply for this job')[0].strip()
        if len(body_text) > 100:
            result['description'] = body_text[:5000]

    _enrich_from_description(result)
    return result


def _scrape_detail_selenium(driver, url: str) -> Dict:
    """Fetch detail page via Selenium (fallback when HTTP gives thin content).

    Caller is responsible for reloading the listing page afterwards.
    """
    result: Dict = {
        'description': None, 'requirements': None,
        'education': None, 'experience': None,
        'salary': None, 'expiry_date': None, 'posted_date': None,
        'employment_type': None, 'location': None, 'company': None,
    }
    if not url or not driver:
        return result
    try:
        driver.get(url)
        try:
            WebDriverWait(driver, 12).until(
                lambda d: d.execute_script("return document.readyState") == "complete"
            )
        except TimeoutException:
            pass
        time.sleep(0.2)   # was 0.35 s; minimal settle for late-injected JSON-LD

        scripts = driver.find_elements(By.CSS_SELECTOR, 'script[type="application/ld+json"]')
        for script in scripts:
            try:
                data = json.loads(script.get_attribute('innerHTML'))
                items = data if isinstance(data, list) else [data]
                for item in items:
                    if not isinstance(item, dict) or item.get('@type') != 'JobPosting':
                        continue
                    parsed = _parse_job_posting_ld(item)
                    for k, v in parsed.items():
                        if v and not result.get(k):
                            result[k] = v
            except (json.JSONDecodeError, TypeError):
                continue

        if not result.get('description') or len(result.get('description', '')) < 50:
            try:
                body_text = driver.find_element(By.TAG_NAME, 'body').text.strip()
                if 'Apply for this job' in body_text:
                    body_text = body_text.split('Apply for this job')[0]
                if body_text and len(body_text) > 100:
                    result['description'] = body_text[:5000]
            except Exception:
                pass

        _enrich_from_description(result)
        result['education'] = validate_extracted_field(result.get('education'))
        result['experience'] = validate_extracted_field(result.get('experience'))

    except Exception as e:
        log.error(f"GoZambiaJobs: Selenium detail scrape failed for {url}: {e}")

    return result


def _scrape_detail_page(driver, url: str) -> Dict:
    """HTTP-first detail scrape with Selenium fallback.

    When HTTP succeeds the browser stays on the listing page.
    Sets ``_used_selenium`` key to ``True`` when Selenium was needed,
    so the caller knows whether to reload the listing.
    """
    result = _scrape_detail_http(url)
    if result.get('description') and len(result['description']) >= _DETAIL_MIN_DESC_LEN:
        log.debug("GoZambiaJobs: detail via HTTP for %s", url)
        result['_used_selenium'] = False
        return result

    log.debug("GoZambiaJobs: HTTP gave thin content, falling back to Selenium for %s", url)
    result = _scrape_detail_selenium(driver, url)
    result['_used_selenium'] = True
    return result


def _merge_detail(card_data: Dict, detail: Dict) -> None:
    """Merge detail-page fields into card_data in-place (card wins for duplicates)."""
    for key in ('description', 'requirements', 'education', 'experience', 'expiry_date', 'posted_date'):
        if detail.get(key):
            card_data[key] = detail[key]
    for key in ('salary', 'employment_type', 'location', 'company'):
        if detail.get(key) and not card_data.get(key):
            card_data[key] = detail[key]


def _reload_listing(driver, config: Dict) -> None:
    """Navigate back to listing and wait for job cards."""
    try:
        driver.get(config.get('url', ''))
        wait_for_jobs(
            driver,
            config.get('wait_selector'),
            config.get('wait_time', 10),
            config.get('name', ''),
            lazy_load=False,
        )
    except Exception:
        pass


def enrich_job_from_detail(
    driver,
    card_data: Dict,
    config: Dict,
    selectors,
    *,
    active_category=None,
) -> Optional[Dict]:
    """HTTP-first detail fetch, merges into card_data. Reloads listing only if Selenium was used."""
    if not config.get('deep_scrape', False) or not driver:
        return card_data
    detail_url = card_data.pop('_detail_url', None)
    if not detail_url:
        return card_data

    used_selenium = False
    try:
        detail = _scrape_detail_page(driver, detail_url)
        used_selenium = detail.pop('_used_selenium', False)
        _merge_detail(card_data, detail)
    except Exception as e:
        log.debug(f"Detail scrape failed for {card_data.get('title')}: {e}")
        used_selenium = True  # assume we may have navigated away
    finally:
        if used_selenium:
            _reload_listing(driver, config)

    if card_data.get('employment_type'):
        card_data['employment_type'] = normalize_employment_type(card_data['employment_type'])

    return card_data


def parse_job_card(
    driver,
    card_element,
    config,
    selectors,
    *,
    active_category=None,
    deep: bool = True,
):
    """Card + optional detail. Use ``deep=False`` for listing-only (cutoff before detail scrape)."""
    card_data = _extract_card_data(card_element, config, selectors, active_category)
    if not card_data or not card_data.get('title'):
        return None

    if deep and config.get('deep_scrape', False) and card_data.get('_detail_url') and driver:
        detail_url = card_data.pop('_detail_url', None)
        used_selenium = False
        try:
            detail = _scrape_detail_page(driver, detail_url)
            used_selenium = detail.pop('_used_selenium', False)
            _merge_detail(card_data, detail)
        except Exception as e:
            log.debug(f"Detail scrape failed for {card_data['title']}: {e}")
            used_selenium = True
        finally:
            if used_selenium:
                _reload_listing(driver, config)

    if card_data.get('employment_type'):
        card_data['employment_type'] = normalize_employment_type(card_data['employment_type'])

    return card_data


def scrape_gozambia(
    platform_config: Dict,
    selenium_config: Dict,
    max_jobs: Optional[int] = None,
    known_fingerprints: Optional[Set[str]] = None,
    stop_after_consecutive_duplicates: int = 5,
    cutoff_date=None,
    active_category: Optional[str] = None,
    save_job_fn: Optional[Callable[[Dict], None]] = None,
) -> List[Dict]:
    platform_name = platform_config['name']
    platform_key = platform_config.get('_key', 'gozambiajobs')
    url = platform_config['url']
    selectors = platform_config['selectors']
    pagination_url_pattern = platform_config.get('pagination_url_pattern')

    log.info(f"Starting scrape of {platform_name}...")
    driver = None
    try:
        driver = init_driver(selenium_config)
        log.debug(f"Loading {url}")
        for attempt in range(3):
            try:
                driver.get(url)
                break
            except Exception:
                quit_driver(driver)
                driver = init_driver(selenium_config)
        else:
            return []

        wait_for_jobs(driver, platform_config.get('wait_selector'), platform_config.get('wait_time', 10), platform_name)

        total_pages = _detect_total_pages(driver)
        if total_pages:
            log.info(f"Total pages found: {total_pages}")
        else:
            log.info("Total pages: unknown (will discover as we paginate)")

        jobs: List[Dict] = []
        seen: set = set()
        page_loads = 0
        _mpl = platform_config.get('max_page_loads', 20)
        max_page_loads = int(_mpl) if _mpl is not None else None  # None = unlimited, rely on cutoff_date/max_jobs
        consecutive_duplicates = 0
        known_fps = known_fingerprints or set()
        start_index = 0
        start_page = int(platform_config.get('start_page', 1)) or 1
        page_num = start_page

        while max_jobs is None or len(jobs) < max_jobs:
            job_cards = driver.find_elements(By.CSS_SELECTOR, selectors['job_cards'])

            page_label = f"{page_num}/{total_pages}" if total_pages else f"{page_num}/?"
            log.debug(f"Page {page_label} — scraping {len(job_cards)} cards")
            page_start = time.time()

            if not job_cards:
                log.warning("No job cards found on page")
                break

            if start_index >= len(job_cards):
                start_index = 0

            jobs_added_this_page = 0
            cutoff_skips_this_page = 0

            for i in range(start_index, len(job_cards)):
                if max_jobs is not None and len(jobs) >= max_jobs:
                    break
                try:
                    current_cards = driver.find_elements(By.CSS_SELECTOR, selectors['job_cards'])
                    if i >= len(current_cards):
                        break
                    card = current_cards[i]

                    job_data = None
                    for retry in range(2):
                        try:
                            # Listing card only first — relative "3d ago" parses to ISO for cutoff without detail scrape.
                            job_data = parse_job_card(
                                driver,
                                card,
                                platform_config,
                                selectors,
                                active_category=active_category,
                                deep=False,
                            )
                            if job_data and job_data.get('title'):
                                break
                        except StaleElementReferenceException:
                            current_cards = driver.find_elements(By.CSS_SELECTOR, selectors['job_cards'])
                            if i < len(current_cards):
                                card = current_cards[i]
                                continue
                            break
                        if retry == 0:
                            driver.execute_script("arguments[0].scrollIntoView({block: 'center'});", card)
                            time.sleep(0.8)

                    if not job_data or not job_data.get('title'):
                        continue

                    job_data['title'] = normalize_title(job_data.get('title'))
                    job_data['company'] = normalize_company(job_data.get('company'))
                    job_data['location'] = normalize_location(job_data.get('location'))

                    if is_non_job_posting(job_data.get('title', '')):
                        log.debug(
                            f"Skipping (non-job posting): {job_data.get('title')} @ {job_data.get('company')}"
                        )
                        continue

                    normalize_job_dates(job_data)

                    if cutoff_date and job_data.get('posted_date'):
                        try:
                            pd = _date.fromisoformat(job_data['posted_date'])
                            if pd < cutoff_date.date():
                                log.debug(
                                    f"Skipping (cutoff, card): {job_data.get('title')} @ {job_data.get('company')} "
                                    f"(posted {job_data['posted_date']} < cutoff {cutoff_date.date()})"
                                )
                                cutoff_skips_this_page += 1
                                continue
                        except (ValueError, TypeError):
                            pass

                    if platform_config.get('deep_scrape'):
                        job_data = enrich_job_from_detail(
                            driver,
                            job_data,
                            platform_config,
                            selectors,
                            active_category=active_category,
                        )
                        if not job_data:
                            continue
                        normalize_job_dates(job_data)
                        if cutoff_date and job_data.get('posted_date'):
                            try:
                                pd2 = _date.fromisoformat(job_data['posted_date'])
                                if pd2 < cutoff_date.date():
                                    log.debug(
                                        f"Skipping (cutoff, detail): {job_data.get('title')} @ "
                                        f"{job_data.get('company')} (posted {job_data['posted_date']} "
                                        f"< cutoff {cutoff_date.date()})"
                                    )
                                    continue
                            except (ValueError, TypeError):
                                pass

                    fingerprint = compute_fingerprint(job_data)

                    if fingerprint in known_fps:
                        consecutive_duplicates += 1
                        log.debug(
                            f"Skipping (duplicate): {job_data.get('title')} "
                            f"[{consecutive_duplicates} consecutive duplicates]"
                        )
                        if consecutive_duplicates >= stop_after_consecutive_duplicates:
                            log.info(
                                f"Stopping early: {consecutive_duplicates} consecutive duplicates "
                                f"— {len(jobs)} jobs collected."
                            )
                            return jobs
                        continue
                    else:
                        consecutive_duplicates = 0

                    uk = job_data.get('application_url') or job_data.get('title')
                    if uk in seen:
                        log.debug(f"Skipping (duplicate URL): {job_data.get('title')}")
                        continue

                    seen.add(uk)
                    job_data['job_fingerprint'] = fingerprint
                    job_data['source_platform'] = platform_key
                    job_data['scraped_at'] = datetime.now(timezone.utc)
                    jobs.append(job_data)
                    jobs_added_this_page += 1

                    if save_job_fn:
                        try:
                            save_job_fn(job_data)
                        except Exception as e:
                            log.error(f"Failed to enqueue job for save: {e}")

                    log.info(f"Scraped job {len(jobs)}: {job_data.get('title')} @ {job_data.get('company')}")
                except Exception as e:
                    log.debug(f"Error processing card {i}: {e}")
                    continue

            page_elapsed = time.time() - page_start
            log.info(f"Page {page_label} — completed in {page_elapsed:.0f}s ({len(jobs)} jobs so far)")

            # GoZambiaJobs sorts newest-first. If every card on this page was
            # rejected by the cutoff and none were added, all deeper pages will
            # be even older — no point paginating further.
            if cutoff_date and cutoff_skips_this_page > 0 and jobs_added_this_page == 0:
                log.info(
                    f"Stopping pagination: all {cutoff_skips_this_page} cards on page {page_num} "
                    f"were before cutoff ({cutoff_date.date()}). No newer jobs on remaining pages."
                )
                break

            current_card_count = len(driver.find_elements(By.CSS_SELECTOR, selectors['job_cards']))

            if (max_jobs is not None and len(jobs) >= max_jobs) or \
               (max_page_loads is not None and page_loads >= max_page_loads):
                break

            current_url = driver.current_url
            if not platform_config.get('skip_try_load_more') and try_load_more(driver, platform_config):
                page_loads += 1
                time.sleep(2.0)
                new_url = driver.current_url
                log.debug(f"try_load_more: clicked next/load-more, page_loads={page_loads}")
                if new_url != current_url:
                    start_index = 0
                else:
                    start_index = current_card_count
                trigger_lazy_loading(driver)
                continue

            if pagination_url_pattern:
                page_num += 1
                next_url = pagination_url_pattern.format(page=page_num)
                log.debug(f"URL pagination: loading page {page_num} — {next_url}")
                try:
                    # Full page load (driver.get) to avoid SPA leaving stale DOM from previous page
                    driver.get(next_url)
                    driver.execute_script("window.scrollTo(0, 0);")
                    wait_for_jobs(
                        driver,
                        platform_config.get('wait_selector'),
                        platform_config.get('wait_time', 15),
                        platform_name,
                    )
                    new_cards = driver.find_elements(By.CSS_SELECTOR, selectors['job_cards'])
                    if new_cards:
                        start_index = 0
                        page_loads += 1
                        trigger_lazy_loading(driver)
                        log.debug(f"URL pagination: loaded page {page_num} ({len(new_cards)} cards)")
                        continue
                    else:
                        log.info(
                            f"Page {page_num}: 0 cards returned — stopping pagination "
                            f"({len(jobs)} jobs collected)."
                        )
                except Exception as e:
                    log.warning(f"URL pagination failed for page {page_num}: {e}", exc_info=True)

            break

        log.info(f"GoZambiaJobs scrape complete: {len(jobs)} jobs collected")
        return jobs

    finally:
        quit_driver(driver)
