from collections.abc import Iterator
from datetime import date

import requests

from ..taxonomy import RULES, words
from .http import get_json

URL = "https://api.ted.europa.eu/v3/notices/search"
FIELDS = [
    "publication-number", "publication-date", "notice-type", "notice-title",
    "buyer-name", "buyer-country", "classification-cpv", "description-proc",
    "description-lot", "title-proc", "title-lot", "estimated-value-proc",
    "estimated-value-cur-proc", "deadline-receipt-tender-date-lot",
    "deadline-receipt-tender-time-lot", "deadline-receipt-request-date-lot",
    "deadline-receipt-request-time-lot", "deadline-receipt-request", "winner-name",
    "result-value-notice", "result-value-cur-notice", "total-value", "total-value-cur",
]
TENDER_TYPES = {"cn-standard", "cn-social", "cn-desg"}
AWARD_TYPES = {"can-standard", "can-social", "can-desg"}


def search_query(start: date, end: date, category: str, keywords: tuple[str, ...],
                 notice_types: str) -> str:
    tags = RULES if category == "all" else (category,)
    prefixes = sorted({prefix for tag in tags for prefix in RULES[tag][1]})
    terms = sorted({words(term) for tag in tags for term in RULES[tag][0]}
                   | {words(term) for term in keywords})
    criteria = [f"classification-cpv = {prefix}*" for prefix in prefixes]
    criteria.extend(
        f'{field} = "{term}"'
        for field in ("notice-title", "description-proc", "description-lot")
        for term in terms if term
    )
    types = set()
    if notice_types != "award":
        types.update(TENDER_TYPES)
    if notice_types != "tender":
        types.update(AWARD_TYPES)
    return (
        f"publication-date >= {start:%Y%m%d} AND publication-date <= {end:%Y%m%d}"
        f" AND notice-type IN ({' '.join(sorted(types))})"
        f" AND ({' OR '.join(criteria)}) SORT BY publication-date DESC"
    )


def fetch_notices(start: date, end: date, category: str = "all",
                  keywords: tuple[str, ...] = (), notice_types: str = "both") -> Iterator[dict]:
    body = {
        "query": search_query(start, end, category, keywords, notice_types),
        "fields": FIELDS, "limit": 100, "scope": "ALL", "paginationMode": "ITERATION",
    }
    seen = set()
    with requests.Session() as session:
        while True:
            page = get_json(session, "POST", URL, json=body.copy())
            notices = page.get("notices")
            if not isinstance(notices, list):
                raise ValueError("TED response is missing the notices list")
            yield from notices
            token = page.get("iterationNextToken")
            if not token:
                break
            if token in seen:
                raise RuntimeError("TED repeated an iteration token")
            seen.add(token)
            body["iterationNextToken"] = token
