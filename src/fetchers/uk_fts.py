from collections.abc import Iterator
from datetime import datetime, timezone
from urllib.parse import parse_qs, urlsplit

import requests

from .http import get_json

URL = "https://www.find-tender.service.gov.uk/api/1.0/ocdsReleasePackages"
# Release packages can contain large embedded OCDS documents.
PAGE_SIZE = 25


def fetch_notices(start: datetime, end: datetime, stages: str | None = None) -> Iterator[dict]:
    params = {
        "updatedFrom": start.astimezone(timezone.utc).strftime("%Y-%m-%dT%H:%M:%S"),
        "updatedTo": end.astimezone(timezone.utc).strftime("%Y-%m-%dT%H:%M:%S"),
        "limit": PAGE_SIZE,
    }
    # The comma-separated combination returns an empty package in API 1.0.
    # Read the complete cursor stream for that combination and classify labels
    # in the normalizer, including combined or amendment tags.
    if stages and stages != "tender,award":
        params["stages"] = stages
    seen = set()
    with requests.Session() as session:
        while True:
            page = get_json(session, "GET", URL, params=params.copy())
            releases = page.get("releases")
            if not isinstance(releases, list):
                raise ValueError("Find a Tender response is missing the releases list")
            yield from releases
            next_link = (page.get("links") or {}).get("next")
            if not next_link:
                break
            # Only the cursor is copied. All requests stay on the official endpoint.
            cursor = parse_qs(urlsplit(next_link).query).get("cursor", [None])[0]
            if not cursor or cursor in seen:
                raise RuntimeError("Invalid or repeated Find a Tender cursor")
            seen.add(cursor)
            params["cursor"] = cursor
