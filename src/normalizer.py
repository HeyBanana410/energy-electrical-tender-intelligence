import math
import re
from collections.abc import Iterator
from dataclasses import dataclass
from datetime import date, datetime, time, timezone
from urllib.parse import quote

import pycountry

from .fetchers.eu_ted import AWARD_TYPES, TENDER_TYPES
from .taxonomy import cpv_code

UTC = timezone.utc
NOTICE_NUMBER = re.compile(r"\d+-\d{4}", re.ASCII)
CAPACITY_UNITS = {unit.lower(): unit for unit in (
    "kW", "MW", "GW", "kWh", "MWh", "GWh", "kV", "kVA", "MVA",
)}
CAPACITY_PATTERN = re.compile(
    rf"\b(?P<amount>\d+(?:\s\d{{3}})*(?:[.,]\d+)*)\s*"
    rf"(?P<unit>{'|'.join(CAPACITY_UNITS)})\b",
    re.IGNORECASE,
)


@dataclass
class Notice:
    item: dict
    texts: tuple[str, ...]
    deadline: datetime | None
    closed: bool = False


def strings(value: object) -> Iterator[str]:
    if isinstance(value, str):
        if value.strip():
            yield " ".join(value.split())
    elif isinstance(value, dict):
        for key in ("eng", "en", "ENG", "EN"):
            if key in value:
                yield from strings(value[key])
        for key, entry in value.items():
            if key not in {"eng", "en", "ENG", "EN"}:
                yield from strings(entry)
    elif isinstance(value, (list, tuple)):
        for entry in value:
            yield from strings(entry)


def first(*values: object) -> str | None:
    return next(strings(values), None)


def unique_strings(value: object) -> list[str]:
    entries = {}
    for entry in strings(value):
        entries.setdefault(entry.casefold(), entry)
    return list(entries.values())


def capacity_spec(texts: tuple[str, ...]) -> str:
    matches = (
        f"{match['amount']} {CAPACITY_UNITS[match['unit'].lower()]}"
        for text in texts for match in CAPACITY_PATTERN.finditer(text)
    )
    return "; ".join(dict.fromkeys(matches))


def days_remaining(deadline: datetime | None, today: date | None) -> int | None:
    if deadline is None:
        return None
    today = today if today is not None else datetime.now(UTC).date()
    return (deadline.astimezone(UTC).date() - today).days


def procurement_category(title: str, texts: tuple[str, ...]) -> str:
    corpus = " ".join((title, *texts)).casefold()
    if any(word in corpus for word in ("transformer", "switchgear", "cable", "substation", "transformateur", "schaltanlage", "umspannwerk")):
        return "grid_equipment"
    if any(word in corpus for word in ("construction", "construction works", "installation", "engineering, procurement", "epc", "works")):
        return "epc_construction"
    if any(word in corpus for word in ("operation and maintenance", "maintenance", "repair", "inspection", "consultancy", "consulting", "services")):
        return "om_services"
    return "other"


def iso_day(value: str | None) -> date | None:
    try:
        return date.fromisoformat((value or "")[:10])
    except ValueError:
        return None


def instant(value: str | None) -> datetime | None:
    try:
        result = datetime.fromisoformat(value or "")
    except ValueError:
        return None
    return result if result.tzinfo else result.replace(tzinfo=UTC)


def country_code(value: object) -> str | None:
    for code in strings(value):
        code = code.upper()
        if code in {"UK", "UKM"}:
            return "GB"
        if code in {"XK", "XKX"}:
            return "XK"
        country = pycountry.countries.get(alpha_2=code) or pycountry.countries.get(alpha_3=code)
        if country:
            return country.alpha_2
    return None


def paired_value(amount: object, currency: object) -> tuple[float | None, str | None]:
    if isinstance(amount, (dict, list, tuple)):
        amount = first(amount)
    if isinstance(amount, bool):
        return None, None
    try:
        number = float(amount)
    except (ValueError, TypeError, OverflowError):
        return None, None
    if not math.isfinite(number) or number < 0:
        return None, None
    codes = unique_strings(currency)
    code = codes[0].upper() if len(codes) == 1 else None
    return number, code if code and re.fullmatch("[A-Z]{3}", code) else None


def ted_deadline(row: dict) -> datetime | None:
    for kind in ("tender", "request"):
        dates = list(strings(row.get(f"deadline-receipt-{kind}-date-lot")))
        times = list(strings(row.get(f"deadline-receipt-{kind}-time-lot")))
        if kind == "request" and not dates:
            dates = list(strings(row.get("deadline-receipt-request")))
        deadlines = []
        for index, raw in enumerate(dates):
            day = iso_day(raw)
            if not day:
                continue
            clock = times[index] if len(times) == len(dates) else ""
            clock = clock or f"23:59:59{raw[10:]}"
            deadline = instant(f"{day}T{clock}")
            deadlines.append(deadline or datetime.combine(day, time.max, UTC))
        if deadlines:
            return max(deadlines)
    return None


def normalize_ted(row: dict, *, today: date | None = None) -> Notice | None:
    kind = first(row.get("notice-type"))
    if kind in TENDER_TYPES:
        stage = "TENDER"
    elif kind in AWARD_TYPES:
        stage = "AWARD"
    else:
        return None
    number = first(row.get("publication-number"))
    published = iso_day(first(row.get("publication-date")))
    title = first(row.get("notice-title"), row.get("title-proc"), row.get("title-lot"))
    if not number or not NOTICE_NUMBER.fullmatch(number) or not published or not title:
        return None
    deadline = ted_deadline(row) if stage == "TENDER" else None
    value, currency = paired_value(row.get("estimated-value-proc"), row.get("estimated-value-cur-proc"))
    value_raw = first(row.get("estimated-value-proc"))
    if value is None and stage == "AWARD":
        value, currency = paired_value(row.get("result-value-notice"), row.get("result-value-cur-notice"))
        value_raw = first(row.get("result-value-notice"))
    if value is None:
        value, currency = paired_value(row.get("total-value"), row.get("total-value-cur"))
        value_raw = first(row.get("total-value"))
    codes = sorted({code for value in strings(row.get("classification-cpv")) if (code := cpv_code(value))})
    item = {
        "notice_id": f"TED-{number}", "source": "TED", "notice_type": stage,
        "title": title, "buyer_name": first(row.get("buyer-name")),
        "country": country_code(row.get("buyer-country")), "published_date": published.isoformat(),
        "deadline_date": deadline.date().isoformat() if deadline else None,
        "estimated_value": value, "currency": currency, "estimated_value_amount": value,
        "estimated_value_currency": currency, "estimated_value_raw": value_raw, "cpv_codes": codes,
        "winning_suppliers": unique_strings(row.get("winner-name")) if stage == "AWARD" else [],
        "official_url": f"https://ted.europa.eu/en/notice/-/detail/{number}",
    }
    texts = tuple(strings([row.get(key) for key in
                          ("notice-title", "title-proc", "title-lot", "description-proc", "description-lot")]))
    item.update(capacity_spec=capacity_spec(texts), days_remaining=days_remaining(deadline, today),
                days_until_deadline=days_remaining(deadline, today), procurement_category=procurement_category(title, texts))
    item["urgency_level"] = _urgency(item["days_remaining"], deadline is not None)
    return Notice(item, texts, deadline)


def fts_cpv(records: list[dict]) -> list[str]:
    codes = set()
    for record in records:
        for raw in [record.get("classification"), *(record.get("additionalClassifications") or [])]:
            if raw and str(raw.get("scheme", "")).upper() == "CPV":
                code = cpv_code(str(raw.get("id", "")))
                if code:
                    codes.add(code)
    return sorted(codes)


def fts_value(value: dict | None) -> tuple[float | None, str | None]:
    value = value or {}
    amount = value.get("amount")
    if amount is None:
        amount = value.get("amountGross")
    return paired_value(amount, value.get("currency"))


def _urgency(remaining: int | None, has_deadline: bool) -> str:
    if not has_deadline or remaining is None:
        return "unknown"
    if remaining < 0:
        return "closed"
    if remaining <= 7:
        return "closing_soon"
    return "open"


def normalize_fts(row: dict, *, today: date | None = None) -> Notice | None:
    tags = set(row.get("tag") or [])
    if tags & {"tenderCancellation", "awardCancellation"}:
        return None
    if tags & {"award", "awardUpdate", "contract", "contractUpdate"}:
        stage = "AWARD"
    elif tags & {"tender", "tenderUpdate", "tenderAmendment"}:
        stage = "TENDER"
    else:
        return None
    tender = row.get("tender") or {}
    awards = row.get("awards") or []
    contracts = row.get("contracts") or []
    published = iso_day(first(row.get("date")))
    title = first(tender.get("title"), [award.get("title") for award in awards],
                  [contract.get("title") for contract in contracts])
    number = first(row.get("id"))
    if not number or not published or not title:
        return None
    if NOTICE_NUMBER.fullmatch(number):
        notice_id = f"FTS-{number}"
        url = f"https://www.find-tender.service.gov.uk/Notice/{number}"
    else:
        ocid = first(row.get("ocid"))
        if not ocid:
            return None
        notice_id = f"FTS-{ocid}:{number}"
        url = f"https://www.find-tender.service.gov.uk/Procurement/{quote(ocid, safe='')}"
    parties = {party.get("id"): party for party in row.get("parties") or [] if party.get("id")}
    buyer = row.get("buyer") or {}
    buyer_party = parties.get(buyer.get("id"), {})
    deadline = None
    if stage == "TENDER":
        deadline = instant(first((tender.get("tenderPeriod") or {}).get("endDate"),
                                 (tender.get("expressionOfInterestPeriod") or {}).get("endDate")))
    lots = tender.get("lots") or []
    records = [tender, *(tender.get("items") or [])]
    selected_awards = [award for award in awards if award.get("status") not in {"cancelled", "unsuccessful"}]
    for record in [*awards, *contracts, *lots]:
        records.extend(record.get("items") or [])
        records.append(record)
    value, currency = fts_value(tender.get("value"))
    value_raw = first((tender.get("value") or {}).get("amount"), (tender.get("value") or {}).get("amountGross"))
    if value is None and stage == "AWARD":
        # A single reported value can be used as a fallback. Lot and contract
        # totals can overlap, so never sum them or combine different currencies.
        for entries in (contracts, selected_awards):
            if len(entries) == 1:
                value, currency = fts_value(entries[0].get("value"))
                if value is not None:
                    source_value = entries[0].get("value") or {}
                    value_raw = first(source_value.get("amount"), source_value.get("amountGross"))
                    break
    names = unique_strings([
        first(supplier.get("name"), parties.get(supplier.get("id"), {}).get("name"))
        for award in selected_awards for supplier in award.get("suppliers") or []
    ]) if stage == "AWARD" else []
    buyer_name = first(buyer.get("name"), buyer_party.get("name"),
                       [party.get("name") for party in parties.values() if "buyer" in (party.get("roles") or [])])
    item = {
        "notice_id": notice_id, "source": "FTS", "notice_type": stage,
        "title": title, "buyer_name": buyer_name, "country": "GB",
        "published_date": published.isoformat(),
        "deadline_date": deadline.date().isoformat() if deadline else None,
        "estimated_value": value, "currency": currency, "estimated_value_amount": value,
        "estimated_value_currency": currency, "estimated_value_raw": value_raw, "cpv_codes": fts_cpv(records),
        "winning_suppliers": names, "official_url": url,
    }
    texts = tuple(strings([title, *[[record.get("title"), record.get("description")]
                                  for record in records]]))
    item.update(capacity_spec=capacity_spec(texts), days_remaining=days_remaining(deadline, today),
                days_until_deadline=days_remaining(deadline, today), procurement_category=procurement_category(title, texts))
    item["urgency_level"] = "closed" if tender.get("status") in {"cancelled", "complete", "unsuccessful", "withdrawn", "terminated"} else _urgency(item["days_remaining"], deadline is not None)
    return Notice(item, texts, deadline, tender.get("status") in
                  {"cancelled", "complete", "unsuccessful", "withdrawn", "terminated"})
