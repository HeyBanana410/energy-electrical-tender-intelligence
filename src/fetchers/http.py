import time
from datetime import datetime, timezone
from email.utils import parsedate_to_datetime

import requests

RETRYABLE = {408, 429, 500, 502, 503, 504}
ATTEMPTS = 5
MAX_RETRY_DELAY = 120


def retry_delay(header: str | None, attempt: int) -> float:
    if header:
        try:
            return max(0, float(header))
        except ValueError:
            try:
                after = parsedate_to_datetime(header)
                if after.tzinfo is None:
                    after = after.replace(tzinfo=timezone.utc)
                return max(0, (after - datetime.now(timezone.utc)).total_seconds())
            except (TypeError, ValueError, OverflowError):
                pass
    return 2 ** attempt


def get_json(session: requests.Session, method: str, url: str, **kwargs) -> dict:
    """Retry read-only requests, including TED's POST search."""
    for attempt in range(ATTEMPTS):
        try:
            with session.request(method, url, timeout=(10, 30), **kwargs) as response:
                if response.status_code not in RETRYABLE or attempt == ATTEMPTS - 1:
                    response.raise_for_status()
                    payload = response.json()
                    if not isinstance(payload, dict):
                        raise ValueError("Expected an API response object")
                    return payload
                delay = retry_delay(response.headers.get("Retry-After"), attempt)
                if delay > MAX_RETRY_DELAY:
                    response.raise_for_status()
        except (requests.Timeout, requests.ConnectionError):
            if attempt == ATTEMPTS - 1:
                raise
            delay = retry_delay(None, attempt)
        time.sleep(delay)
    raise AssertionError("HTTP retry loop exhausted")
