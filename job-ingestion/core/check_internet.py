"""Check internet connectivity by attempting to reach a URL."""
import requests


def check_internet(url: str = "https://www.google.com", timeout: int = 10) -> bool:
    """Return True if the given URL is reachable, False otherwise."""
    try:
        resp = requests.get(url, timeout=timeout)
        return resp.status_code < 400
    except Exception:
        return False
