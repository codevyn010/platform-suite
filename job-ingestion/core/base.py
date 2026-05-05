from typing import List, Dict, Optional, Set, Callable
from datetime import datetime, timezone, date as _date
from selenium import webdriver
from selenium.webdriver.chrome.service import Service
from selenium.webdriver.chrome.options import Options
from selenium.webdriver.common.by import By
from selenium.webdriver.support.ui import WebDriverWait
from selenium.webdriver.support import expected_conditions as EC
from selenium.common.exceptions import (
    TimeoutException,
    NoSuchElementException,
    NoSuchWindowException,
    WebDriverException,
)
from webdriver_manager.chrome import ChromeDriverManager
from selenium_stealth import stealth
from pathlib import Path
import json
import logging
import hashlib
import os
import time
import re

import requests as _requests

from core.date_utils import parse_job_date

# ── Shared HTTP detail-fetch utilities ───────────────────────────────────────

_HTTP_HEADERS = {
    "User-Agent": (
        "Mozilla/5.0 (Macintosh; Intel Mac OS X 10_15_7) "
        "AppleWebKit/537.36 (KHTML, like Gecko) Chrome/120.0.0.0 Safari/537.36"
    ),
    "Accept": "text/html,application/xhtml+xml,application/xml;q=0.9,*/*;q=0.8",
    "Accept-Language": "en-US,en;q=0.5",
}
_LD_JSON_RE = re.compile(
    r'<script[^>]+type\s*=\s*["\']application/ld\+json["\'][^>]*>(.*?)</script>',
    re.DOTALL | re.IGNORECASE,
)


def http_get_html(url: str, timeout: float = 15.0) -> Optional[str]:
    """Fetch a page's HTML via plain HTTP — no browser needed.

    Returns the response text on success, ``None`` on any network or HTTP error.
    Useful as a fast first-pass before falling back to Selenium.
    """
    try:
        r = _requests.get(url, timeout=timeout, headers=_HTTP_HEADERS)
        r.raise_for_status()
        return r.text
    except Exception:
        return None


def extract_json_ld_jobs(html: str) -> List[Dict]:
    """Return every ``JobPosting`` JSON-LD object found in *html*.

    Handles: plain object, list of objects, ``@graph`` wrappers.
    """
    results: List[Dict] = []
    for m in _LD_JSON_RE.finditer(html):
        block = m.group(1).strip()
        if not block:
            continue
        # Some sites (e.g. MyJobMag) embed literal newlines and tabs
        # inside JSON string values, which is invalid JSON.  Normalise
        # all control-class whitespace to spaces so json.loads() succeeds.
        block = block.replace('\r\n', ' ').replace('\n', ' ').replace('\r', ' ').replace('\t', ' ')
        try:
            data = json.loads(block)
        except Exception:
            continue
        items = data if isinstance(data, list) else [data]
        for item in items:
            if not isinstance(item, dict):
                continue
            if item.get("@type") == "JobPosting":
                results.append(item)
            for sub in item.get("@graph", []):
                if isinstance(sub, dict) and sub.get("@type") == "JobPosting":
                    results.append(sub)
    return results

log = logging.getLogger("scraper")

DESCRIPTION_NOISE_KEYWORDS = [
    'manage', 'responsible', 'ensure', 'coordinate', 'maintain', 'support',
    'record', 'update', 'interact', 'documentation', 'team', 'customers',
    'handling', 'process', 'ensuring', 'reporting', 'tasks', 'duties',
    'messages', 'database', 'daily', 'assist', 'prepare', 'monitor',
]


def _is_docker() -> bool:
    return Path('/.dockerenv').exists() or os.environ.get('DOCKER_CONTAINER') == '1'


def _kill_stale_chromedrivers() -> None:
    """Kill any zombie chromedriver / Chrome-for-Testing processes left over from
    a previous crashed run.  Runs silently — errors are intentionally swallowed."""
    import subprocess, signal
    targets = ['chromedriver', 'Google Chrome for Testing', 'chromium-driver']
    for name in targets:
        try:
            result = subprocess.run(
                ['pgrep', '-f', name],
                capture_output=True, text=True,
            )
            for pid_str in result.stdout.strip().splitlines():
                try:
                    pid = int(pid_str)
                    if pid != os.getpid():
                        os.kill(pid, signal.SIGKILL)
                except (ValueError, ProcessLookupError, PermissionError):
                    pass
        except Exception:
            pass


def init_driver(selenium_config: Dict):
    chrome_options = Options()
    if selenium_config['headless']:
        chrome_options.add_argument('--headless=new')
    if selenium_config['disable_gpu']:
        chrome_options.add_argument('--disable-gpu')
    if selenium_config['no_sandbox']:
        chrome_options.add_argument('--no-sandbox')
        chrome_options.add_argument('--disable-setuid-sandbox')  # also required on GCP/Cloud Run
    if selenium_config['disable_dev_shm']:
        chrome_options.add_argument('--disable-dev-shm-usage')
    chrome_options.add_argument('--window-size=1920,1080')
    chrome_options.add_argument('--disable-blink-features=AutomationControlled')
    chrome_options.add_argument('--disable-extensions')
    chrome_options.add_argument('--dns-prefetch-disable')
    chrome_options.add_experimental_option("excludeSwitches", ["enable-automation"])
    chrome_options.add_experimental_option('useAutomationExtension', False)
    if selenium_config.get('page_load_strategy'):
        chrome_options.page_load_strategy = selenium_config['page_load_strategy']

    if selenium_config.get('block_images'):
        # Prevent Chrome from downloading images — meaningfully faster on
        # image-heavy job listing and detail pages.
        chrome_options.add_experimental_option(
            'prefs', {'profile.managed_default_content_settings.images': 2}
        )

    if _is_docker():
        # --single-process is unstable under load; use remote-debugging-pipe only
        chrome_options.add_argument('--remote-debugging-pipe')

    # Use CHROME_BIN when set (Chromium on ARM64, Chrome on AMD64)
    chrome_bin = os.environ.get('CHROME_BIN')
    if chrome_bin and Path(chrome_bin).exists():
        chrome_options.binary_location = chrome_bin

    # Prefer system chromedriver (installed by apt alongside chromium on ARM64).
    # Fall back to webdriver-manager on amd64 where Chrome is installed manually.
    import shutil
    _system_chromedriver = (
        shutil.which('chromedriver')
        or shutil.which('chromium.chromedriver')
        or shutil.which('chromium-driver')
    )

    def _resolve_driver_path() -> str:
        if _system_chromedriver:
            log.info(f"Using system chromedriver: {_system_chromedriver}")
            return _system_chromedriver
        driver_path = ChromeDriverManager().install()
        if 'THIRD_PARTY_NOTICES' in driver_path or not driver_path.endswith('chromedriver'):
            p = Path(driver_path).parent / 'chromedriver'
            if p.exists():
                return str(p)
            p_exe = Path(driver_path).parent / 'chromedriver.exe'
            if p_exe.exists():
                return str(p_exe)
        return driver_path

    last_err = None
    for attempt in range(3):
        if attempt > 0:
            # Previous attempt failed — clear any zombies before retrying.
            _kill_stale_chromedrivers()
            time.sleep(2)
        try:
            driver_path = _resolve_driver_path()
            service = Service(driver_path)
            driver = webdriver.Chrome(service=service, options=chrome_options)
            platform_name = "Linux" if _is_docker() else "Win32"
            stealth(
                driver,
                languages=["en-US", "en"],
                vendor="Google Inc.",
                platform=platform_name,
                webgl_vendor="Intel Inc.",
                renderer="Intel Iris OpenGL Engine",
                fix_hairline=True,
            )
            driver.set_page_load_timeout(selenium_config['page_load_timeout'])
            driver.implicitly_wait(selenium_config['implicit_wait'])
            return driver
        except Exception as e:
            last_err = e
            time.sleep(1 + attempt)
    raise last_err


def init_driver_uc(selenium_config: Dict):
    """SeleniumBase UC-mode driver for bypassing Cloudflare."""
    from seleniumbase import Driver

    headless = selenium_config.get('headless', True)
    last_err = None
    for attempt in range(3):
        try:
            driver = Driver(
                uc=True,
                headless=headless,
                incognito=True,
                agent=(
                    "Mozilla/5.0 (Windows NT 10.0; Win64; x64) "
                    "AppleWebKit/537.36 (KHTML, like Gecko) "
                    "Chrome/131.0.0.0 Safari/537.36"
                ),
            )
            driver.set_page_load_timeout(selenium_config['page_load_timeout'])
            driver.implicitly_wait(selenium_config['implicit_wait'])
            return driver
        except Exception as e:
            last_err = e
            time.sleep(1 + attempt)
    raise last_err


def quit_driver(driver):
    if not driver:
        return
    try:
        driver.quit()
    except Exception:
        pass
    # Force-kill the underlying chromedriver process if quit() left it alive.
    # This prevents the 60-second Selenium timeout that blocks the next run.
    try:
        import signal
        service = getattr(driver, 'service', None)
        proc = getattr(service, 'process', None) if service else None
        if proc and proc.poll() is None:   # still running
            proc.kill()
            proc.wait(timeout=5)
    except Exception:
        pass


def wait_for_jobs(
    driver,
    wait_selector: Optional[str],
    wait_time: int,
    platform_name: str = "",
    *,
    lazy_load: bool = True,
):
    """Wait for listing cards. ``lazy_load=False`` skips heavy scroll pauses (use after returning from a detail page)."""
    if not wait_selector:
        return
    try:
        WebDriverWait(driver, wait_time).until(
            EC.presence_of_element_located((By.CSS_SELECTOR, wait_selector))
        )
        if lazy_load:
            trigger_lazy_loading(driver)
    except TimeoutException:
        log.warning(f"Timeout waiting for jobs on {platform_name}")


def trigger_lazy_loading(driver):
    try:
        for i in range(3):
            driver.execute_script(f"window.scrollTo(0, {(i + 1) * 500});")
            time.sleep(1.0)
        driver.execute_script("window.scrollTo(0, 0);")
        time.sleep(1)
    except Exception:
        pass


def try_load_more(driver, config: Dict) -> bool:
    """Try to advance to the next page via configured selector, common CSS patterns, or text detection."""
    try:
        sel = config.get('load_more') or config.get('next_page')
        if sel:
            for el in driver.find_elements(By.CSS_SELECTOR, sel):
                try:
                    if el.is_displayed():
                        driver.execute_script("arguments[0].click();", el)
                        return True
                except Exception:
                    continue

        common_next_selectors = [
            'a[rel="next"]',
            'li.next a', 'li.next button',
            '.pagination .next a', '.pagination .next',
            'a.next', 'button.next',
            'nav[aria-label="pagination"] a:last-child',
            '.pager .next a',
            'a[aria-label="Next"]', 'a[aria-label="Next page"]',
        ]
        for selector in common_next_selectors:
            try:
                elements = driver.find_elements(By.CSS_SELECTOR, selector)
                for el in elements:
                    if el.is_displayed():
                        driver.execute_script("arguments[0].click();", el)
                        return True
            except Exception:
                continue

        for el in driver.find_elements(By.TAG_NAME, 'button') + \
                   driver.find_elements(By.TAG_NAME, 'a'):
            text = (el.text or '').strip().lower()
            if any(k in text for k in (
                'load more', 'show more', 'more jobs',
                'next', 'next page', 'view more',
            )):
                try:
                    if el.is_displayed():
                        driver.execute_script("arguments[0].click();", el)
                        return True
                except Exception:
                    continue
        return False
    except Exception:
        return False


# ── Non-job posting filter (shared across all platforms) ─────────────────────

_NON_JOB_TITLE_RE = re.compile(
    r'\b('
    r'request\s+for\s+quotations?|RFQ|RFP|tender|'
    r'executive\s+short\s+courses?|short\s+courses?|training\s+courses?|'
    r'host\s+organisations?|host\s+centers?|'
    r'TOR\s+for|terms\s+of\s+reference|'
    r'call\s+for\s+(proposals?|applications?|submissions?)|'
    r'notice\s+of\s+(vacancy|intent)|invitation\s+to\s+bid'
    r')\b',
    re.IGNORECASE,
)


def is_non_job_posting(title: str, description: str = "") -> bool:
    """Return True when a listing is not a genuine job posting.

    Filters out RFQs, tenders, training courses, terms of reference,
    calls for proposals, and similar non-job content that appears on
    job boards alongside real vacancies.
    """
    if title and _NON_JOB_TITLE_RE.search(title):
        return True
    return False


def safe_find(element, selector: str, attribute: str = 'text') -> Optional[str]:
    try:
        found = element.find_element(By.CSS_SELECTOR, selector)
        return found.text.strip() if attribute == 'text' else found.get_attribute(attribute)
    except NoSuchElementException:
        return None


def safe_find_all(element, selector: str) -> List:
    try:
        return element.find_elements(By.CSS_SELECTOR, selector)
    except NoSuchElementException:
        return []


def clean_text(text: Optional[str]) -> Optional[str]:
    if not text:
        return None
    text = re.sub(r'[\x00-\x1F\x7F-\x9F]', '', text)
    cleaned = ' '.join(text.split())
    labels = [
        'Location:', 'Salary:', 'Company:', 'Posted:', 'Closing Date:',
        'Deadline:', 'Job Type:', 'Employment Type:', 'Read More',
        'Show More', 'View More', 'Expiration Date:', 'Apply By:', 'Job Status:',
    ]
    lower = cleaned.lower()
    for label in labels:
        if lower.startswith(label.lower()):
            cleaned = cleaned[len(label):].strip()
            lower = cleaned.lower()
    return cleaned.strip(' .')


def normalize_employment_type(text: Optional[str]) -> Optional[str]:
    if not text:
        return None
    t = text.lower()
    if 'full' in t and 'time' in t: return 'Full-time'
    if 'part' in t and 'time' in t: return 'Part-time'
    if 'contract' in t: return 'Contract'
    if 'temp' in t or 'locum' in t: return 'Temporary'
    if 'intern' in t: return 'Internship'
    if 'consult' in t: return 'Consultancy'
    if 'volunteer' in t: return 'Volunteer'
    if 'remote' in t: return 'Remote'
    if 'hybrid' in t: return 'Hybrid'
    return text.title()[:50]


def extract_salary(text: Optional[str]) -> Optional[str]:
    if not text:
        return None
    patterns = [
        r'(?:ZMW|ZMK)\s*[\d,]+(?:\.\d+)?[kK]?(?:\s*-\s*(?:ZMW|ZMK)?\s*[\d,]+(?:\.\d+)?[kK]?)?(?:\s*(?:per|/)\s*(?:month|year|annum))?',
        r'K\s*[\d,]{2,}(?:\.\d+)?[kK]?(?:\s*-\s*K?\s*[\d,]{2,}(?:\.\d+)?[kK]?)?(?:\s*(?:per|/)\s*(?:month|year|annum))?',
        r'(?:KSh|Ksh|KES)\.?\s*[\d,]+[kK]?(?:\s*-\s*[\d,]+[kK]?)?(?:\s*(?:per|/)\s*(?:month|year|annum))?',
        r'[\d,]+[kK]?\s*(?:-\s*[\d,]+[kK]?\s*)?(?:KSh|Ksh|KES|ZMW|ZMK)',
        r'(?:Salary|Pay|Remuneration):\s*([^\n]+)',
        r'(?:Competitive|Negotiable|Market related)',
    ]
    for pattern in patterns:
        match = re.search(pattern, text, re.IGNORECASE)
        if match:
            return (match.group(1).strip()
                    if match.lastindex and match.lastindex >= 1
                    else match.group(0).strip())
    return None


def _normalize_bullets(text: str) -> str:
    """Convert bullet-point characters to newlines so section extractors work line by line.

    GoZambiaJobs (and many sites) embed bullet chars (•, ⁠, ◦, ▪, ►) directly
    in the JSON-LD description text — no HTML tags, no newlines — causing content
    to run together: "Key Responsibilities•Task one•Task two".
    """
    return re.sub(r'\s*[•·▪▸►◦‣⁃⁠]\s*', '\n', text)


def extract_education_from_text(text: Optional[str]) -> Optional[str]:
    if not text:
        return None

    # Normalise bullet chars so each requirement becomes its own line
    text = _normalize_bullets(text)

    stop_labels = (
        r'Location|Salary|Job\s*Type|Employment|Apply|Responsibilities|Deadline|'
        r'About\s*the|Key\s*Responsibilities|How\s+to\s+Apply|Application\s+Instructions?|'
        r'To\s+Apply|Send|Submit|Email|CV|Resume|Interested\s+Candidates?|'
        r'Application\s+Procedure|Additional\s+Skills|Attributes|'
        r'Experience|Skills?\s+Required'
    )
    reject_keywords = [
        'email', 'send', 'submit', 'apply', 'cv', 'resume', 'mail', 'application',
        'interested', 'candidates', 'bank', 'insurance', 'bakery',
        'cafe', 'restaurant', 'hotel', 'resort', 'boutique',
    ]

    def is_valid_education(t: str) -> bool:
        if not t or len(t) < 3 or len(t) > 250:
            return False
        lower = t.lower()
        if any(kw in lower for kw in reject_keywords):
            return False
        substring_kws = [
            'degree', 'bachelor', 'master', 'phd', 'diploma', 'undergraduate',
            'postgraduate', 'university', 'certificate', 'grade 12', 'grade twelve',
            'grade 11', 'grade 10', 'grade 9', 'grade 7',
            'technician', 'o level', 'a level', 'matric',
            'kcse', 'kcpe', 'knec',
            'form 4', 'form 5', 'form 6', 'form four', 'form five', 'form six',
            'advanced level', 'ordinary level',
            'artisan', 'craft certificate', 'trade certificate',
            'professional certificate', 'national diploma', 'higher national diploma',
            'vocational', 'technical training',
        ]
        exact_kws = ['ba', 'ma', 'hnd', 'ond', 'bsc', 'msc', 'mba', 'gcse',
                     'cpa', 'acca', 'cfa', 'cpa-k', 'ca', 'cima', 'cipd', 'pmp']
        if any(k in lower for k in substring_kws):
            return True
        return any(re.search(rf'\b{k}\b', lower) for k in exact_kws)

    header_pat = (
        r'(?:^|\n)(?:Min(?:imum)?\s+)?'
        r'(Qualifications?|Education|Academic\s+Requirements?|Candidate\s+(?:Specification|Requirements?))'
        r'\s*:?\s*([^\n]+(?:\n(?!' + stop_labels + r')[^\n]+)*)'
    )
    for m in re.finditer(header_pat, text, re.IGNORECASE):
        for line in m.group(2).strip().split('\n'):
            line = line.strip(' \t.,-\u2013\u2022\u00b7')
            if is_valid_education(line) and not re.search(r'\d+\s*\+?\s*years?', line, re.I):
                return line[:200]

    for line in text.split('\n'):
        line = line.strip(' \t.,-\u2013\u2022\u00b7')
        if is_valid_education(line):
            trimmed = re.split(r'(?i)' + stop_labels, line)[0].strip()
            if is_valid_education(trimmed):
                return trimmed[:200]

    degree_pat = (
        r'\b(Bachelor|Master|PhD|Doctorate|Degree|Diploma|Certificate|BSc|BA|MSc|MA|MBA|HND|OND|'
        r'Undergraduate|Postgraduate|KCSE|KCPE|Form\s+(?:Four|Five|Six|\d)|Grade\s+1[0-2]|'
        r'Artisan|Craft|Vocational|Technical\s+Training|National\s+Diploma|CPA|ACCA|CFA)'
        r'(?:\'s)?(?:\s+(?:Degree|of|in|Certificate|Qualification))?(?:\s+[\w\s,/&()-]+?)?(?=\.|;|\n|$)'
    )
    search_text = text[:1000]
    req = re.search(
        r'\b(?:Requirements|Qualifications|Education)\b(?:[\s\S]*?)(?:Experience|Responsibilities|How\s+to\s+apply|$)',
        text, re.I,
    )
    if req:
        search_text = req.group(0)
    for m in re.finditer(degree_pat, search_text, re.I):
        candidate = m.group(0).strip(' .,-\u2013\u2022\u00b7')
        if is_valid_education(candidate) and len(candidate) > 10:
            return candidate[:200]
    return None


def extract_requirements_section(text: Optional[str]) -> Optional[str]:
    """Extract the requirements / qualifications block from a job description.

    Strategy
    --------
    1. Normalise bullet characters to newlines (GoZambiaJobs embeds • in JSON-LD).
    2. Search for common section headings (including "Qualifications & Requirements").
    3. Capture everything up to the next section heading or end of text.
    4. Fallback: look for the heading and content on the same line (no trailing newline).
    """
    if not text or len(text) < 30:
        return None

    text = _normalize_bullets(text)

    req_headers = (
        # "Qualifications & Requirements" / "Requirements & Qualifications" (GoZambiaJobs)
        r'Qualifications?\s+(?:&|and)\s+Requirements?|'
        r'Requirements?\s+(?:&|and)\s+Qualifications?|'
        # Plain section titles
        r'(?:Key\s+)?Requirements?|'
        r'(?:Key\s+)?Qualifications?|'
        r'Job\s+Requirements?|'
        r'(?:Minimum|Essential|Mandatory|Basic)\s+Requirements?|'
        r'(?:Minimum\s+)?Requirements?\s+for\s+(?:the\s+)?(?:Role|Position|Job)|'
        r'Person\s+Spec(?:ification)?s?|'
        r'Candidate\s+(?:Requirements?|Spec(?:ification)?s?|Profile)|'
        r'Skills?\s+(?:Required|and\s+Experience|&\s+Experience)|'
        r'Required\s+(?:Qualifications?|Skills?|Experience)|'
        r'Desired\s+(?:Qualifications?|Skills?)|'
        r'Min(?:imum)?\s+Qualifications?|'
        r'Education(?:\s+(?:Requirements?|and\s+Experience|&\s+Experience))?|'
        r'Academic\s+Requirements?|'
        r'Knowledge,?\s+Skills?\s+(?:and|&)\s+(?:Abilities|Experience)|'
        r'(?:Competenc(?:ies|e)|Attributes?)\s+Required|'
        r'What\s+You(?:\'ll|\'re)?\s+(?:Need|Bring|Have)|'
        r'What\s+We(?:\'re|\s+Are)\s+Looking\s+For|'
        r'Must\s+Have|'
        r'Preferred\s+(?:Qualifications?|Skills?|Requirements?)|'
        r'(?:The\s+)?Ideal\s+Candidate|'
        r'Applicants?\s+(?:Must|Should|Are\s+Required\s+to)|'
        r'Successful\s+Candidate|'
        r'Job\s+(?:Requirements?|Specifications?)|'
        r'Role\s+Requirements?|'
        r'Technical\s+(?:Skills?|Requirements?|Competenc(?:ies|e))'
    )
    stop_headers = (
        r'How\s+to\s+Apply|Application\s+(?:Instructions?|Process|Procedure|Method)|'
        r'To\s+Apply|Application\s+Process|Contact\s+(?:Us|Information)|'
        r'Benefits?|Compensation|Salary|'
        r'About\s+(?:Us|the\s+(?:Role|Company|Organis?ation))|'
        r'(?:Key\s+)?(?:Duties\s+and\s+)?Responsibilities?|'
        r'Job\s+(?:Summary|Description|Overview|Scope)|'
        r'Overview|Background|Introduction|We\s+Offer|What\s+We\s+Offer|'
        r'Terms\s+of\s+(?:Service|Employment)|Working\s+(?:Hours|Conditions)|'
        r'Additional\s+Information|Note\b'
    )

    # Primary: header on its own line, content on the next line(s)
    pattern = (
        rf'(?:^|\n)\s*(?:{req_headers})\s*:?\s*\n'
        rf'([\s\S]{{20,2500}}?)'
        rf'(?=\n\s*(?:{stop_headers})\s*:?\s*\n|\Z)'
    )
    m = re.search(pattern, text, re.IGNORECASE | re.MULTILINE)
    if m:
        section = m.group(1).strip()
        if len(section) >= 20:
            return section[:2500]

    # Secondary: content starts on the same line as the header (no newline after label)
    #   e.g. "Qualifications & RequirementsDegree or Diploma in Accounting..."
    inline_pattern = (
        rf'(?:^|\n)\s*(?:{req_headers})\s*:?\s*(.{{20,2500}}?)'
        rf'(?=\n\s*(?:{stop_headers})\s*:?\s*\n|\Z)'
    )
    m2 = re.search(inline_pattern, text, re.IGNORECASE | re.MULTILINE)
    if m2:
        section = m2.group(1).strip()
        if len(section) >= 20:
            return section[:2500]

    # Fallback: inline label + rest of line only
    inline = re.search(
        rf'(?:^|\n)\s*(?:{req_headers})\s*:\s*(.{{20,500}}?)(?:\n|$)',
        text, re.IGNORECASE | re.MULTILINE,
    )
    if inline:
        candidate = inline.group(1).strip()
        if len(candidate) >= 20:
            return candidate[:500]

    return None


def extract_experience_from_text(text: Optional[str]) -> Optional[str]:
    if not text:
        return None

    # Normalise bullet chars so each requirement is on its own line,
    # preventing experience text from bleeding into the next bullet point.
    text = _normalize_bullets(text)

    num_words = r'(?:one|two|three|four|five|six|seven|eight|nine|ten|eleven|twelve|fifteen|twenty|\d+)'
    adj = r'(?:\w+\s+){0,3}'
    patterns = [
        rf'\b({num_words}[\+]?\s*(?:[-\u2013to]+\s*{num_words})?\s*years?[\'\u2019]?\s+(?:of\s+)?(?:relevant\s+)?(?:professional\s+)?(?:work\s+)?{adj}experience(?:\s+in\s+[\w\s,&-]+)?)',
        rf'\b((?:at\s+least|minimum\s+(?:of\s+)?){num_words}\s*[\+]?\s*years?[\'\u2019]?(?:\s+of)?\s+(?:relevant\s+)?(?:work\s+)?{adj}experience)',
        rf'\b({num_words}\s*[\+]?\s*years?[\'\u2019]?\s+(?:relevant\s+)?(?:professional\s+)?(?:work\s+)?{adj}experience)',
    ]

    def clean_exp(exp: str) -> str:
        exp = re.sub(r'\s+[a-z]{1,3}$', '', exp, flags=re.I)
        if len(exp) > 100:
            # Stop at sentence end, newline, or a new requirement starting
            m = re.search(r'^(.{20,100}?)(?:\.|;|\n|[•·▪▸►◦‣⁃]|$)', exp)
            if m:
                exp = m.group(1)
        return exp.strip(' .,-\u2013\u2022\u00b7')

    req = re.search(
        r'(?:^|\n)\s*(?:Requirements|Experience|Knowledge\s+&\s+Experience|Qualifications|Required\s+Experience|Candidate\s+Requirements?)\s*'
        r'(?:[\s\S]*?)(?:\bEducation\b|Responsibilities|How\s+to\s+apply|Location|Salary|$)',
        text, re.I,
    )
    search_block = re.sub(r'\s+', ' ', req.group(0) if req else text)

    for pat in patterns:
        m = re.search(pat, search_block, re.I)
        if m:
            result = clean_exp(m.group(1))
            if len(result) > 5:
                return result[:150]

    header_pat = r'(?:^|\n)(Experience|Professional\s+Experience|Work\s+Experience)\s*:?\s*([^\n]+)'
    hm = re.search(header_pat, text, re.I)
    if hm and not re.search(r'Knowledge\s*&\s*Experience', hm.group(0), re.I):
        candidate = hm.group(2).strip()
        if re.search(rf'{num_words}\s*[\+]?\s*years?', candidate, re.I):
            result = clean_exp(candidate)
            if len(result) > 5:
                return result[:150]
    return None


def validate_extracted_field(value: Optional[str], max_length: int = 150) -> Optional[str]:
    """Returns None if value looks like a description fragment rather than a genuine qualification."""
    if not value or value.lower() == 'null' or len(value.strip()) < 3:
        return None
    if len(value) > max_length:
        return None
    if any(kw in value.lower() for kw in DESCRIPTION_NOISE_KEYWORDS):
        return None
    return value.strip()


def normalize_job_dates(job_data: Dict) -> Dict:
    """Normalize date fields to ISO format; propagate expiry_date to closing_date when missing."""
    for field in ('posted_date', 'expiry_date', 'closing_date'):
        if job_data.get(field):
            try:
                dt = parse_job_date(str(job_data[field]))
                if dt:
                    job_data[field] = dt.date().isoformat()
                else:
                    job_data[field] = clean_text(str(job_data[field]))
            except Exception:
                pass

    if job_data.get('expiry_date') and not job_data.get('closing_date'):
        job_data['closing_date'] = job_data['expiry_date']

    return job_data


def compute_fingerprint(job: Dict) -> str:
    """SHA-256 hash of title|company|location. Same values = same job (duplicate)."""
    t = (job.get('title') or '').strip().lower()
    c = (job.get('company') or job.get('employer') or '').strip().lower()
    loc = (job.get('location') or '').strip().lower()
    if not t and not c:
        return hashlib.sha256(
            (job.get('application_url') or datetime.now().isoformat()).encode()
        ).hexdigest()
    return hashlib.sha256(f"{t}|{c}|{loc}".encode('utf-8')).hexdigest()


def normalize_to_schema(job: Dict) -> Dict:
    """Map a raw scraped job dict to the canonical DB field names defined in JOB_SCHEMA."""
    from config.global_config import JOB_SCHEMA

    result: Dict = {}
    for field_name, field_def in JOB_SCHEMA.items():
        source_fields = field_def.get('source_fields')
        if not source_fields:
            # Set by the storage layer (fingerprint, scores, timestamps, etc.)
            continue
        for src in source_fields:
            val = job.get(src)
            if val is not None and val != '':
                result[field_name] = val
                break
        else:
            result[field_name] = None
    return result


def normalize_title(text: Optional[str]) -> Optional[str]:
    if not text:
        return None
    text = re.sub(r'\(.*?\)', '', text)
    month_pat = (
        r'(?:Jan(?:uary)?|Feb(?:ruary)?|Mar(?:ch)?|Apr(?:il)?|May|Jun(?:e)?|'
        r'Jul(?:y)?|Aug(?:ust)?|Sep(?:tember)?|Oct(?:ober)?|Nov(?:ember)?|Dec(?:ember)?)'
    )
    text = re.sub(rf'\s+{month_pat}\s+\d{{4}}.*$', '', text, flags=re.I)
    text = re.sub(r'\s+\d{4}.*$', '', text)
    text = ' '.join(text.replace(' - ', ' ').replace(' \u2013 ', ' ').split())
    return text.strip(' .,-\u2013')


def normalize_company(text: Optional[str]) -> Optional[str]:
    if not text:
        return None
    return ' '.join(text.split()).strip(' .,-\u2013')


def normalize_location(text: Optional[str]) -> Optional[str]:
    if not text:
        return None
    return ' '.join(re.sub(r'\(.*?\)', '', text).split()).strip(' .,-\u2013')


def extract_section_by_heading(driver, heading_texts) -> Optional[str]:
    try:
        for ht in heading_texts:
            xpath = (
                f"//h1[contains(translate(normalize-space(.), 'ABCDEFGHIJKLMNOPQRSTUVWXYZ', 'abcdefghijklmnopqrstuvwxyz'), '{ht}')]"
                f" | //h2[contains(translate(normalize-space(.), 'ABCDEFGHIJKLMNOPQRSTUVWXYZ', 'abcdefghijklmnopqrstuvwxyz'), '{ht}')]"
                f" | //h3[contains(translate(normalize-space(.), 'ABCDEFGHIJKLMNOPQRSTUVWXYZ', 'abcdefghijklmnopqrstuvwxyz'), '{ht}')]"
                f" | //h4[contains(translate(normalize-space(.), 'ABCDEFGHIJKLMNOPQRSTUVWXYZ', 'abcdefghijklmnopqrstuvwxyz'), '{ht}')]"
                f" | //h5[contains(translate(normalize-space(.), 'ABCDEFGHIJKLMNOPQRSTUVWXYZ', 'abcdefghijklmnopqrstuvwxyz'), '{ht}')]"
                f" | //h6[contains(translate(normalize-space(.), 'ABCDEFGHIJKLMNOPQRSTUVWXYZ', 'abcdefghijklmnopqrstuvwxyz'), '{ht}')]"
                f" | //strong[contains(translate(normalize-space(.), 'ABCDEFGHIJKLMNOPQRSTUVWXYZ', 'abcdefghijklmnopqrstuvwxyz'), '{ht}')]"
                f" | //b[contains(translate(normalize-space(.), 'ABCDEFGHIJKLMNOPQRSTUVWXYZ', 'abcdefghijklmnopqrstuvwxyz'), '{ht}')]"
            )
            elems = driver.find_elements(By.XPATH, xpath)
            if not elems:
                continue
            for el in elems:
                try:
                    sib = el.find_element(By.XPATH, 'following-sibling::*[1]')
                    text = sib.text.strip()
                    if text:
                        return clean_text(text)
                except Exception:
                    try:
                        parent = el.find_element(By.XPATH, '..')
                        paras = parent.find_elements(By.TAG_NAME, 'p')
                        if paras:
                            acc = ' '.join([p.text for p in paras if p.text])
                            if acc.strip():
                                return clean_text(acc)
                    except Exception:
                        continue
        return None
    except Exception:
        return None


def scrape(
    parse_fn: Callable,
    platform_config: Dict,
    selenium_config: Dict,
    max_jobs: int = 1000,
    known_fingerprints: Optional[Set[str]] = None,
    stop_after_consecutive_duplicates: int = 5,
    stop_after_consecutive_old: int = 5,
    cutoff_date: Optional[datetime] = None,
    wait_for_jobs_fn: Optional[Callable] = None,
    try_load_more_fn: Optional[Callable] = None,
    trigger_lazy_fn: Optional[Callable] = None,
    save_job_fn: Optional[Callable] = None,
) -> List[Dict]:
    platform_name = platform_config['name']
    platform_key = platform_config.get('_key', platform_name.lower().replace(' ', ''))

    url = platform_config['url']
    selectors = platform_config['selectors']
    wait_selector = platform_config.get('wait_selector')
    wait_time = platform_config.get('wait_time', 10)
    pagination_url_pattern = platform_config.get('pagination_url_pattern')

    log.info(f"Starting scrape of {platform_name}...")
    use_uc = platform_config.get('driver_type') == 'uc'
    max_page_loads = int(platform_config.get('max_page_loads', 100))
    max_session_retries = int(platform_config.get('max_session_retries', 3))

    jobs: List[Dict] = []
    seen: set = set()
    known_fps = known_fingerprints or set()
    page_loads = 0
    consecutive_duplicates = 0
    consecutive_old = 0
    page_num = 1
    start_index = 0
    _jobs_before_page = 0
    resume_url = url

    for session_attempt in range(1, max_session_retries + 1):
        driver = None
        try:
            driver = init_driver_uc(selenium_config) if use_uc else init_driver(selenium_config)
            load_url = resume_url
            if session_attempt > 1:
                log.info(f"[{platform_name}] Retry {session_attempt}/{max_session_retries} "
                         f"— reopening browser at {load_url} ({len(jobs)} jobs so far)")
            else:
                log.info(f"Loading {load_url} (driver={'UC' if use_uc else 'standard'})")

            for attempt in range(3):
                try:
                    driver.get(load_url)
                    break
                except Exception:
                    quit_driver(driver)
                    driver = init_driver_uc(selenium_config) if use_uc else init_driver(selenium_config)
            else:
                log.warning(f"[{platform_name}] Could not load URL after 3 attempts.")
                continue

            if wait_for_jobs_fn:
                wait_for_jobs_fn(driver)
            else:
                wait_for_jobs(driver, wait_selector, wait_time, platform_name)

            current_url = driver.current_url

            while len(jobs) < max_jobs:
                job_cards = driver.find_elements(By.CSS_SELECTOR, selectors['job_cards'])
                if start_index > len(job_cards):
                    start_index = 0

                for i in range(start_index, len(job_cards)):
                    if len(jobs) >= max_jobs:
                        break
                    try:
                        current_cards = driver.find_elements(By.CSS_SELECTOR, selectors['job_cards'])
                        if i >= len(current_cards):
                            break
                        card = current_cards[i]

                        job_data = None
                        for retry in range(2):
                            try:
                                job_data = parse_fn(driver, card, platform_config, selectors)
                                if job_data and job_data.get('title'):
                                    break
                            except Exception:
                                if retry == 0:
                                    current_cards = driver.find_elements(
                                        By.CSS_SELECTOR, selectors['job_cards']
                                    )
                                    if i < len(current_cards):
                                        card = current_cards[i]
                                        continue
                                break
                            if retry == 0:
                                driver.execute_script(
                                    "arguments[0].scrollIntoView({block: 'center'});", card
                                )
                                time.sleep(0.8)

                        if not job_data or not job_data.get('title'):
                            continue

                        job_data['title'] = normalize_title(job_data.get('title'))
                        job_data['company'] = normalize_company(job_data.get('company'))
                        job_data['location'] = normalize_location(job_data.get('location'))
                        fingerprint = compute_fingerprint(job_data)

                        normalize_job_dates(job_data)

                        if cutoff_date and job_data.get('posted_date'):
                            try:
                                pd = _date.fromisoformat(job_data['posted_date'])
                                if pd < cutoff_date.date():
                                    if job_data.get('is_featured'):
                                        log.debug(
                                            f"Skipping featured/pinned card with old date "
                                            f"({job_data['posted_date']}): {job_data.get('title')}"
                                        )
                                        continue
                                    consecutive_old += 1
                                    log.debug(
                                        f"Skipping old job ({job_data['posted_date']}): {job_data.get('title')}"
                                    )
                                    if consecutive_old >= stop_after_consecutive_old:
                                        log.info(
                                            f"Reached {consecutive_old} consecutive jobs older than "
                                            f"{cutoff_date.date()} -- stopping early"
                                        )
                                        return jobs
                                    continue
                                else:
                                    consecutive_old = 0
                            except (ValueError, TypeError):
                                consecutive_old = 0

                        if fingerprint in known_fps:
                            consecutive_duplicates += 1
                            if consecutive_duplicates >= stop_after_consecutive_duplicates:
                                return jobs
                            continue
                        else:
                            consecutive_duplicates = 0

                        uk = job_data.get('application_url') or job_data.get('title')
                        if uk in seen:
                            continue

                        seen.add(uk)
                        job_data['job_fingerprint'] = fingerprint
                        job_data['source_platform'] = platform_key
                        job_data['scraped_at'] = datetime.now(timezone.utc)
                        jobs.append(job_data)
                        log.info(
                            f"Scraped job {len(jobs)}: {job_data.get('title')} @ {job_data.get('company')}"
                        )
                        if save_job_fn:
                            save_job_fn(job_data)
                    except Exception:
                        continue

                current_card_count = len(driver.find_elements(By.CSS_SELECTOR, selectors['job_cards']))

                if len(jobs) >= max_jobs or page_loads >= max_page_loads:
                    break

                loaded = False

                if try_load_more_fn:
                    loaded = try_load_more_fn(driver)
                elif not pagination_url_pattern:
                    loaded = try_load_more(driver, platform_config)

                if loaded:
                    page_loads += 1
                    time.sleep(1.5)
                    new_url = driver.current_url
                    if new_url != current_url:
                        start_index = 0
                    else:
                        start_index = current_card_count
                    current_url = new_url
                    resume_url = current_url
                    if trigger_lazy_fn:
                        trigger_lazy_fn(driver)
                    else:
                        trigger_lazy_loading(driver)
                    continue

                if pagination_url_pattern:
                    if page_num > 1 and len(jobs) == _jobs_before_page:
                        log.info(
                            f"URL pagination: page {page_num} yielded 0 new jobs "
                            f"— stopping early to avoid scraping stale pages"
                        )
                        break

                    _jobs_before_page = len(jobs)
                    page_num += 1
                    next_url = pagination_url_pattern.format(page=page_num)
                    try:
                        driver.get(next_url)
                        time.sleep(2.0)
                        if wait_for_jobs_fn:
                            wait_for_jobs_fn(driver)
                        else:
                            wait_for_jobs(driver, wait_selector, wait_time, platform_name)
                        new_cards = driver.find_elements(By.CSS_SELECTOR, selectors['job_cards'])
                        if new_cards:
                            start_index = 0
                            current_url = driver.current_url
                            resume_url = current_url
                            page_loads += 1
                            if trigger_lazy_fn:
                                trigger_lazy_fn(driver)
                            else:
                                trigger_lazy_loading(driver)
                            log.info(f"URL pagination: loaded page {page_num} ({len(new_cards)} cards)")
                            continue
                        else:
                            log.info(f"URL pagination: page {page_num} returned 0 cards -- stopping")
                    except Exception as e:
                        log.warning(f"URL pagination failed for page {page_num}: {e}")

                    break

                break

            # Completed normally (no crash) — no retry needed
            break

        except (NoSuchWindowException, WebDriverException) as win_err:
            log.warning(
                f"[{platform_name}] Browser session lost ({type(win_err).__name__}), "
                f"{len(jobs)} jobs collected so far."
            )
            if session_attempt >= max_session_retries:
                log.warning(f"[{platform_name}] All {max_session_retries} session retries exhausted.")
            else:
                start_index = 0
                time.sleep(3)
        finally:
            quit_driver(driver)

    return jobs