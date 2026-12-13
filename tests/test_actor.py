import asyncio
import json
from datetime import date, datetime, timedelta, timezone
from pathlib import Path
from unittest.mock import AsyncMock, Mock, call

import pytest
import requests
import yaml
from jsonschema import Draft7Validator, FormatChecker

from ops import ai_fixer, canary_monitor
from src import main
from src.fetchers import eu_ted, http, uk_fts
from src.normalizer import normalize_fts, normalize_ted
from src.taxonomy import SUB_CATEGORIES, categorize, classify_sub_category

ROOT = Path(__file__).resolve().parents[1]
NOW = datetime(2026, 12, 8, 12, tzinfo=timezone.utc)
TODAY = NOW.date()


@pytest.fixture
def ted():
    return {
        "publication-number": "123456-2026", "publication-date": "2026-12-08+01:00",
        "notice-type": "cn-standard", "notice-title": {"deu": "Solaranlage", "eng": "Solar PV"},
        "buyer-name": {"deu": ["City of Essen"]}, "buyer-country": ["DEU"],
        "classification-cpv": ["09332000", "09332000-5"],
        "deadline-receipt-tender-date-lot": ["2026-12-08+01:00", "2026-12-09+01:00"],
        "deadline-receipt-tender-time-lot": ["11:00:00+01:00", "23:45:00+01:00"],
        "estimated-value-proc": "125000.50", "estimated-value-cur-proc": "EUR",
    }


@pytest.fixture
def fts():
    return {
        "id": "113456-2026", "ocid": "ocds-h6vhtk-sample", "date": "2026-12-07T16:15:00Z",
        "tag": ["award", "contract"], "buyer": {"id": "A"},
        "parties": [{"id": "A", "name": "Council", "roles": ["buyer"]},
                    {"id": "S", "name": "Grid Works Ltd", "roles": ["supplier"]}],
        "tender": {"title": "Switchgear", "status": "complete", "lots": [{
            "id": "1", "items": [{"classification": {"scheme": "CPV", "id": "31214000-9"}}],
        }]},
        "awards": [{"status": "pending", "suppliers": [{"id": "S"}, {"name": "GRID WORKS LTD"}],
                    "value": {"amountGross": 12340, "currency": "GBP"}},
                   {"status": "unsuccessful", "suppliers": [{"name": "Unsuccessful supplier"}]}],
    }


@pytest.mark.parametrize(("text", "codes", "category", "extra", "expected"), [
    ("Solar-PV installation", [], "all", (), "solar_bess"),
    ("Battery Energy Storage System", ["45310000"], "all", (), "solar_bess"),
    ("RESOLARED roof", [], "all", (), None),
    ("Network M & E services", [], "electrical_equipment", (), "electrical_equipment"),
    ("No sector terms", ["31310000"], "electrical_equipment", (), "electrical_equipment"),
    ("No sector terms", ["31110000"], "solar_bess", (), None),
    ("micro-grid survey", [], "all", ("Micro Grid",), "custom"),
    ("custom project", [], "solar_bess", ("custom project",), "custom"),
])
def test_taxonomy(text, codes, category, extra, expected):
    assert categorize([text], codes, category, extra) == expected


@pytest.mark.parametrize(("title", "description", "codes", "expected"), [
    ("Rooftop photovoltaics", "New grid connection required", ["31170000"], "Solar PV"),
    ("Solar PV and BESS", "", ["09332000"], "BESS"),
    ("Electrical works", "New Umspannwerk with high-voltage cables", [], "Substation & Transformer"),
    ("Electrical works", "", ["31321300"], "HV Cables & Grid"),
    ("EV charging points with a transformer", "", ["31170000"], "EV Charging"),
    ("Equipment supply", "", ["31681500"], "EV Charging"),
    ("Electrical works", "", ["45310000"], "Other Energy"),
])
def test_technical_sub_category(title, description, codes, expected):
    assert classify_sub_category(title, [description], iter(codes)) == expected


def test_ted_fields_and_deadline(ted):
    notice = normalize_ted(ted, today=TODAY)
    expected = {
        "notice_id": "TED-123456-2026", "source": "TED", "notice_type": "TENDER",
        "title": "Solar PV", "buyer_name": "City of Essen", "country": "DE",
        "published_date": "2026-12-08", "deadline_date": "2026-12-09",
        "estimated_value": 125000.50, "currency": "EUR", "cpv_codes": ["09332000"],
        "winning_suppliers": [], "official_url": "https://ted.europa.eu/en/notice/-/detail/123456-2026",
        "capacity_spec": "", "days_remaining": 1,
    }
    assert {key: notice.item[key] for key in expected} == expected
    assert notice.item["days_until_deadline"] == 1
    assert notice.item["procurement_category"] == "other"
    assert notice.item["estimated_value_amount"] == 125000.50
    assert notice.item["estimated_value_currency"] == "EUR"
    assert notice.item["estimated_value_raw"] == "125000.50"
    assert notice.item["urgency_level"] == "closing_soon"
    assert notice.deadline.astimezone(timezone.utc).hour == 22
    ted.update({"notice-type": "can-standard", "estimated-value-proc": None,
                "result-value-notice": "0", "result-value-cur-notice": "EUR",
                "winner-name": {"deu": ["Supplier"], "eng": ["Supplier", "Other supplier"]}})
    award = normalize_ted(ted).item
    assert award["notice_type"] == "AWARD" and award["deadline_date"] is None
    assert award["estimated_value"] == 0 and award["currency"] == "EUR"
    assert award["winning_suppliers"] == ["Supplier", "Other supplier"]


def test_ted_capacity_from_multilingual_titles_and_descriptions(ted):
    ted.update({
        "notice-title": {"eng": "50MW solar installation", "deu": "Solaranlage mit 50 MW"},
        "description-lot": {"eng": ["Battery storage with 200 mwh and a 110 kV connection.",
                                    "Upgrade to 400 kV with a 2 500kVA transformer."]},
    })
    assert normalize_ted(ted, today=TODAY).item["capacity_spec"] == (
        "50 MW; 200 MWh; 110 kV; 400 kV; 2 500 kVA"
    )


def test_fts_ocds_lots_and_winners(fts):
    item = normalize_fts(fts).item
    expected = {
        "notice_id": "FTS-113456-2026", "source": "FTS", "notice_type": "AWARD",
        "title": "Switchgear", "country": "GB", "buyer_name": "Council",
        "published_date": "2026-12-07", "deadline_date": None, "estimated_value": 12340,
        "currency": "GBP", "cpv_codes": ["31214000"], "winning_suppliers": ["Grid Works Ltd"],
        "official_url": "https://www.find-tender.service.gov.uk/Notice/113456-2026",
        "capacity_spec": "", "days_remaining": None,
    }
    assert {key: item[key] for key in expected} == expected
    assert item["days_until_deadline"] is None
    assert item["procurement_category"] == "grid_equipment"
    fts["tag"] = ["planning", "tender"]
    fts["tender"].update({"status": "active", "tenderPeriod": {"endDate": "2026-12-08T22:30:00Z"}})
    notice = normalize_fts(fts)
    assert notice.item["notice_type"] == "TENDER" and notice.item["winning_suppliers"] == []
    assert notice.deadline.hour == 22
    fts["tag"] = ["tenderCancellation"]
    assert normalize_fts(fts) is None


@pytest.mark.parametrize(("end_date", "deadline_date", "remaining"), [
    ("2026-12-09T00:30:00+01:00", "2026-12-09", 0),
    ("2026-12-07T22:30:00Z", "2026-12-07", -1),
    (None, None, None),
    ("invalid", None, None),
])
def test_fts_tender_budget_capacity_and_utc_countdown(fts, end_date, deadline_date, remaining):
    fts["tag"] = ["tender"]
    fts["tender"].update({
        "title": "2.5 MW battery tender", "description": "Includes 5 MWh storage at 11 kV.",
        "value": {"amount": 0, "amountGross": 100, "currency": "GBP"},
        "tenderPeriod": {"endDate": end_date},
    })
    item = normalize_fts(fts, today=TODAY).item
    assert item["capacity_spec"] == "2.5 MW; 5 MWh; 11 kV"
    assert (item["estimated_value"], item["currency"]) == (0, "GBP")
    assert (item["deadline_date"], item["days_remaining"]) == (deadline_date, remaining)
    assert item["days_until_deadline"] == remaining


def test_deadline_derivative_and_procurement_category_boundaries(ted):
    from src.normalizer import procurement_category
    assert normalize_ted({**ted, "deadline-receipt-tender-date-lot": ["not-a-date"]}).item["days_until_deadline"] is None
    assert procurement_category("Transformer supply", ()) == "grid_equipment"
    assert procurement_category("Civil construction works", ()) == "epc_construction"
    assert procurement_category("Consultancy services", ()) == "om_services"


def test_missing_commercial_fields_in_both_sources(ted, fts):
    for key in ("estimated-value-proc", "estimated-value-cur-proc",
                "deadline-receipt-tender-date-lot", "deadline-receipt-tender-time-lot"):
        del ted[key]
    fts["tag"] = ["tender"]
    fts["tender"].update(value=None, tenderPeriod=None, description=None)
    for item in (normalize_ted(ted).item, normalize_fts(fts).item):
        assert item["capacity_spec"] == ""
        assert all(item[key] is None for key in (
            "estimated_value", "currency", "deadline_date", "days_remaining",
        ))


def test_schema_defaults_and_outputs(ted, fts):
    actor = json.loads((ROOT / ".actor/actor.json").read_text())
    input_schema = json.loads((ROOT / ".actor" / actor["input"]).read_text())
    values = {key: field["default"] for key, field in input_schema["properties"].items()}
    assert main.Settings.from_input(values) == main.Settings()
    dataset = json.loads((ROOT / ".actor" / actor["storages"]["dataset"]).read_text())
    assert set(input_schema["properties"]["sub_categories"]["items"]["enum"]) == set(SUB_CATEGORIES)
    assert set(dataset["fields"]["properties"]["sub_category"]["enum"]) == set(SUB_CATEGORIES)
    Draft7Validator.check_schema(dataset["fields"])
    validator = Draft7Validator(dataset["fields"], format_checker=FormatChecker())
    current_item = {**normalize_ted(ted).item, "category_tag": "solar_bess", "sub_category": "Solar PV"}
    validator.validate(current_item)
    legacy_item = {key: value for key, value in current_item.items()
                   if key not in {"capacity_spec", "days_remaining", "sub_category"}}
    validator.validate(legacy_item)
    validator.validate({**normalize_fts(fts).item, "category_tag": "electrical_equipment"})
    overview = dataset["views"]["overview"]
    assert overview["transformation"]["fields"] == [
        "notice_type", "procurement_category", "title", "buyer_name", "country", "days_until_deadline",
    ]
    assert overview["display"]["properties"]["official_url"]["format"] == "link"


@pytest.mark.parametrize("invalid", [{"published_days_back": 61}, {"max_results": True},
                                      {"deduplicate": "false"}, {"countries": ["EU"]},
                                      {"deduplicate_across_runs": "false"},
                                      {"keywords": "solar"}, {"notice_types": "other"},
                                      {"sub_categories": "BESS"}, {"sub_categories": ["Wind"]},
                                      {"sub_categories": [None]}, []])
def test_invalid_input(invalid):
    with pytest.raises(ValueError):
        main.Settings.from_input(invalid)


def test_ted_request_uses_iteration_token(monkeypatch):
    request = Mock(side_effect=[{"notices": [{"x": 1}], "iterationNextToken": "opaque"},
                                {"notices": [{"x": 2}]}])
    monkeypatch.setattr(eu_ted, "get_json", request)
    rows = list(eu_ted.fetch_notices(TODAY, TODAY, "solar_bess", ('PV" OR bogus',), "award"))
    assert rows == [{"x": 1}, {"x": 2}]
    first = request.call_args_list[0].kwargs["json"]
    assert first["paginationMode"] == "ITERATION"
    assert "classification-cpv = 0933*" in first["query"]
    assert 'description-lot = "pv or bogus"' in first["query"]
    assert "can-standard" in first["query"] and "cn-standard" not in first["query"]
    assert "iterationNextToken" not in first
    assert request.call_args.kwargs["json"]["iterationNextToken"] == "opaque"


def test_fts_request_preserves_opaque_cursor_and_endpoint(monkeypatch):
    request = Mock(side_effect=[
        {"releases": [{"id": 1}], "links": {"next": "https://elsewhere.invalid/?cursor=a%2Bb%3D"}},
        {"releases": [{"id": 2}]},
    ])
    monkeypatch.setattr(uk_fts, "get_json", request)
    assert list(uk_fts.fetch_notices(NOW - timedelta(days=1), NOW, "award")) == [
        {"id": 1}, {"id": 2},
    ]
    assert request.call_args_list[0].kwargs["params"]["updatedFrom"] == "2026-12-07T12:00:00"
    assert request.call_args_list[0].kwargs["params"]["limit"] == 25
    assert request.call_args.kwargs["params"]["stages"] == "award"
    assert request.call_args.args[2] == uk_fts.URL
    assert request.call_args.kwargs["params"]["cursor"] == "a+b="


def test_fts_combined_stage_request_uses_complete_feed(monkeypatch):
    releases = [{"tag": ["planning", "tender"]}, {"tag": ["award", "contract"]}]
    request = Mock(return_value={"releases": releases})
    monkeypatch.setattr(uk_fts, "get_json", request)
    assert list(uk_fts.fetch_notices(NOW, NOW, "tender,award")) == releases
    assert "stages" not in request.call_args.kwargs["params"]


def test_retry_after_and_timeout(monkeypatch):
    transient = Mock(status_code=429, headers={"Retry-After": "12"})
    success = Mock(status_code=200)
    success.json.return_value = {"ok": True}
    sleep = Mock()
    monkeypatch.setattr(http.time, "sleep", sleep)
    session = Mock()
    session.request.side_effect = [
        requests.Timeout(), MockContext(transient), MockContext(success),
    ]
    assert http.get_json(session, "GET", "https://example.com") == {"ok": True}
    assert sleep.call_args_list == [call(1), call(12)]


class MockContext:
    def __init__(self, value):
        self.value = value

    def __enter__(self):
        return self.value

    def __exit__(self, *_):
        return None


def test_filters_date_country_stage_and_expiry(monkeypatch, ted, fts):
    old = {**ted, "publication-date": "2026-11-01"}
    expired = {**ted, "deadline-receipt-tender-date-lot": ["2026-12-08+01:00"],
               "deadline-receipt-tender-time-lot": ["11:00:00+01:00"]}
    irrelevant = {**ted, "notice-title": {"eng": "Hospital"}, "classification-cpv": []}
    monkeypatch.setattr(eu_ted, "fetch_notices", lambda *_: (row for row in [old, expired, irrelevant, ted]))
    monkeypatch.setattr(uk_fts, "fetch_notices", lambda *_: (row for row in [fts]))
    settings = main.Settings.from_input({"countries": ["de", "GB"], "active_only": True})
    local_now = NOW.astimezone(timezone(timedelta(hours=13)))
    assert {r["notice_id"]: r["days_remaining"] for r in main.matching_notices(settings, local_now)} == {
        "TED-123456-2026": 1, "FTS-113456-2026": None,
    }
    settings = main.Settings.from_input({"countries": ["de"], "notice_types": "tender"})
    assert [r["notice_id"] for r in main.matching_notices(settings, NOW)] == ["TED-123456-2026"]


@pytest.mark.parametrize(("country_filter", "expected"), [
    ([], ["DE", "GB", "FR"]),
    (["DE"], ["DE"]),
    (["UK"], ["GB"]),
    (["gB", " uk "], ["GB"]),
    (["GB", "FR"], ["GB", "FR"]),
])
def test_precise_country_filter(monkeypatch, ted, fts, country_filter, expected):
    french = {**ted, "publication-number": "123457-2026", "buyer-country": ["FRA"]}
    missing = {**ted, "publication-number": "123458-2026", "buyer-country": None}
    monkeypatch.setattr(eu_ted, "fetch_notices", lambda *_: (row for row in [ted, french, missing]))
    fetch_uk = Mock(side_effect=lambda *_: (row for row in [fts]))
    monkeypatch.setattr(uk_fts, "fetch_notices", fetch_uk)
    settings = main.Settings.from_input({"countries": country_filter})
    expected_countries = expected if country_filter else [*expected, None]
    assert [item["country"] for item in main.matching_notices(settings, NOW)] == expected_countries
    assert fetch_uk.call_count == int("GB" in expected)


def test_sub_category_filter_preserves_legacy_matching(monkeypatch, ted, fts):
    battery = {**ted, "publication-number": "123457-2026", "notice-title": "Battery energy storage"}
    general = {**ted, "publication-number": "123458-2026", "notice-title": "Electrical works",
               "classification-cpv": ["45310000"]}
    unrelated = {**ted, "publication-number": "123459-2026", "notice-title": "Hospital",
                 "classification-cpv": []}
    monkeypatch.setattr(eu_ted, "fetch_notices", lambda *_: (row for row in [ted, battery, general, unrelated]))
    monkeypatch.setattr(uk_fts, "fetch_notices", lambda *_: (row for row in [fts]))

    def results(raw):
        return [(item["category_tag"], item["sub_category"])
                for item in main.matching_notices(main.Settings.from_input(raw), NOW)]

    expected = [("solar_bess", "Solar PV"), ("electrical_equipment", "Substation & Transformer"),
                ("solar_bess", "BESS"), ("electrical_equipment", "Other Energy")]
    assert results({}) == results({"countries": [], "sub_categories": []}) == expected
    assert results({"countries": ["DE"], "sub_categories": ["BESS", "Other Energy"]}) == expected[2:]
    assert results({"countries": ["UK"], "sub_categories": ["BESS"]}) == []
    assert results({"category": "solar_bess", "sub_categories": ["Other Energy"]}) == []


def fake_actor(history=None):
    actor = Mock()
    actor.is_at_home.return_value = False
    store = Mock()
    store.get_value = AsyncMock()
    store.set_value = AsyncMock()

    async def get_value(key):
        return store.charge_states if key == "charge_states.json" else store.record

    async def set_value(key, value):
        if key == "charge_states.json":
            store.charge_states = value.copy()
        else:
            store.record = value.copy()

    store.record = history
    store.charge_states = {}
    store.get_value.side_effect = get_value
    store.set_value.side_effect = set_value
    actor.open_key_value_store = AsyncMock(return_value=store)
    actor.push_data = AsyncMock()
    actor.charge = AsyncMock()
    actor.set_status_message = AsyncMock()
    actor.get_charging_manager.return_value.compute_push_data_limit.return_value = 1
    return actor, store


def fingerprint(item):
    import hashlib
    return hashlib.sha256(json.dumps([
        item["notice_id"], item.get("deadline_date"), item.get("notice_type"), item.get("status"),
    ], sort_keys=True).encode()).hexdigest()


def test_dedup_max_results_and_charge_order(monkeypatch):
    candidates = [{"notice_id": key} for key in ("recent", "old", "old", "new", "uncapped")]
    monkeypatch.setattr(main, "matching_notices", lambda *_: (item for item in candidates))
    seeded = {fingerprint(candidates[0]): "2026-12-07", fingerprint(candidates[1]): "2026-09-09", "invalid": "garbage"}
    actor, store = fake_actor(seeded)
    settings = main.Settings(max_results=2, dedupStoreName="test-history")
    written = asyncio.run(main.run(actor, settings, NOW))
    assert written == 2
    ops = [entry for entry in actor.mock_calls if entry[0] in {"push_data", "charge"}]
    assert ops == [
        call.push_data(candidates[1]), call.charge(event_name="matched-notice"),
        call.push_data(candidates[3]), call.charge(event_name="matched-notice"),
    ]
    assert store.record[fingerprint(candidates[0])] == "2026-12-07"
    assert store.record[fingerprint(candidates[1])] == "2026-12-08"
    assert store.record[fingerprint(candidates[3])] == "2026-12-08"
    actor.push_data.reset_mock()
    actor.charge.reset_mock()
    assert asyncio.run(main.run(actor, main.Settings(max_results=1, dedupStoreName="test-history"), NOW)) == 1
    actor.push_data.assert_awaited_once_with(candidates[4])


def test_no_charge_or_history_after_failed_push(monkeypatch):
    monkeypatch.setattr(main, "matching_notices", lambda *_: (item for item in [{"notice_id": "1"}]))
    actor, store = fake_actor()
    actor.push_data.side_effect = OSError("write failed")
    with pytest.raises(OSError, match="write failed"):
        asyncio.run(main.run(actor, main.Settings(dedupStoreName="test-history"), NOW))
    actor.charge.assert_not_awaited()
    assert store.record == {}


def test_same_notice_id_only_emitted_and_charged_once(monkeypatch):
    items = [{"notice_id": "same", "status": "open"}, {"notice_id": "same", "status": "changed"}]
    monkeypatch.setattr(main, "matching_notices", lambda *_: (item for item in items))
    actor, _ = fake_actor()
    assert asyncio.run(main.run(actor, main.Settings(), NOW)) == 1
    actor.push_data.assert_awaited_once()
    actor.charge.assert_awaited_once_with(event_name="matched-notice")
    assert actor.push_data.await_args.args[0]["cross_run_dedup_applied"] is False


def test_persistent_charge_ledger_skips_changed_notice_id_after_success(monkeypatch):
    items = [{"notice_id": "TED-123456-2026", "status": "open"}]
    monkeypatch.setattr(main, "matching_notices", lambda *_: (item for item in items))
    actor, store = fake_actor()
    settings = main.Settings(dedupStoreName="test-history")

    assert asyncio.run(main.run(actor, settings, NOW)) == 1
    assert store.charge_states[items[0]["notice_id"]]["charged"] is True
    actor.charge.assert_awaited_once_with(event_name="matched-notice")

    items[:] = [{"notice_id": "TED-123456-2026", "status": "amended"}]
    assert asyncio.run(main.run(actor, settings, NOW)) == 1
    assert actor.push_data.await_count == 2
    actor.charge.assert_awaited_once_with(event_name="matched-notice")


def test_limited_permissions_status_and_output_flag(monkeypatch):
    monkeypatch.setattr(main, "matching_notices", lambda *_: (item for item in [{"notice_id": "one"}]))
    actor, _ = fake_actor()
    actor.open_key_value_store.side_effect = PermissionError("limited permissions")
    settings = main.Settings(dedupStoreName="history")
    assert asyncio.run(main.run(actor, settings, NOW)) == 1
    actor.set_status_message.assert_awaited_once()
    assert actor.push_data.await_args.args[0]["cross_run_dedup_applied"] is False


@pytest.mark.parametrize("input_overrides", [
    {"deduplicate_across_runs": False, "deduplicate": True},
    {"deduplicate_across_runs": True, "deduplicate": False},
])
def test_charge_failure_is_nonfatal_and_dedup_false_is_run_local(monkeypatch, input_overrides):
    monkeypatch.setattr(main, "matching_notices",
                        lambda *_: (item for item in [{"notice_id": "1"}, {"notice_id": "1"}]))
    actor, store = fake_actor({"1": "2026-12-08"})
    actor.charge.side_effect = RuntimeError("charging disabled")
    assert asyncio.run(main.run(actor, main.Settings.from_input(input_overrides), NOW)) == 1
    actor.open_key_value_store.assert_not_awaited()
    store.get_value.assert_not_awaited()
    store.set_value.assert_not_awaited()
    actor.push_data.assert_awaited_once()
    actor.charge.assert_awaited_once_with(event_name="matched-notice")


def test_cross_run_dedup_uses_existing_named_store(monkeypatch):
    monkeypatch.setattr(main, "matching_notices",
                        lambda *_: (item for item in [{"notice_id": "TED-123456-2026"}]))
    first, store = fake_actor()
    second, _ = fake_actor()
    second.open_key_value_store.return_value = store
    settings = main.Settings.from_input({"deduplicate_across_runs": True, "dedupStoreName": "test-history"})

    assert asyncio.run(main.run(first, settings, NOW)) == 1
    assert asyncio.run(main.run(second, settings, NOW + timedelta(days=1))) == 0
    for actor in (first, second):
        actor.open_key_value_store.assert_awaited_once_with(name="test-history")
    assert store.record[fingerprint({"notice_id": "TED-123456-2026"})] == TODAY.isoformat()
    first.charge.assert_awaited_once_with(event_name="matched-notice")
    second.push_data.assert_not_awaited()
    second.charge.assert_not_awaited()


def test_history_capacity_prunes_existing_records_and_new_writes(monkeypatch):
    assert main.HISTORY_CAPACITY == 50_000
    monkeypatch.setattr(main, "HISTORY_CAPACITY", 3)
    monkeypatch.setattr(main, "matching_notices",
                        lambda *_: (item for item in [{"notice_id": "new"}]))
    same_day = TODAY.isoformat()
    actor, store = fake_actor({"first": same_day, "oldest": "2026-12-07",
                               "second": same_day, "third": same_day})

    assert asyncio.run(main.run(actor, main.Settings(dedupStoreName="test-history"), NOW + timedelta(days=1))) == 1
    assert store.record[fingerprint({"notice_id": "new"})] == "2026-12-09"


def test_empty_and_budget_exhausted(monkeypatch):
    actor, _ = fake_actor()
    monkeypatch.setattr(main, "matching_notices", lambda *_: (item for item in []))
    assert asyncio.run(main.run(actor, main.Settings(), NOW)) == 0
    monkeypatch.setattr(main, "matching_notices", lambda *_: (item for item in [{"notice_id": "1"}]))
    actor.get_charging_manager.return_value.compute_push_data_limit.return_value = 0
    assert asyncio.run(main.run(actor, main.Settings(), NOW)) == 0
    actor.push_data.assert_not_awaited()
    actor.charge.assert_not_awaited()


def test_cloud_history_lock_is_released():
    queue = Mock()
    queue.list_and_lock_head = AsyncMock(return_value={"items": [{"id": "lock-id"}]})
    queue.delete_request_lock = AsyncMock()

    async def fail_while_locked():
        async with main.history_lock(queue):
            raise OSError("write failed")

    with pytest.raises(OSError):
        asyncio.run(fail_while_locked())
    queue.delete_request_lock.assert_awaited_once_with("lock-id")


def test_overlapping_cloud_runs_share_history(monkeypatch):
    monkeypatch.setattr(main, "matching_notices",
                        lambda *_: (item for item in [{"notice_id": "only"}]))
    first, store = fake_actor()
    second, _ = fake_actor()
    second.open_key_value_store.return_value = store
    for actor in (first, second):
        actor.is_at_home.return_value = True
        actor.configuration.user_id = "account"

    async def overlapping():
        lock = asyncio.Lock()

        @main.asynccontextmanager
        async def history_lock(_):
            async with lock:
                yield

        monkeypatch.setattr(main, "history_lock", history_lock)
        monkeypatch.setattr(main, "history_queue", AsyncMock(return_value=object()))
        return await asyncio.gather(*(main.run(actor, main.Settings(dedupStoreName="test-history"), NOW) for actor in (first, second)))

    assert sorted(asyncio.run(overlapping())) == [0, 1]
    assert first.push_data.await_count + second.push_data.await_count == 1
    assert first.charge.await_count + second.charge.await_count == 1
    assert store.record[fingerprint({"notice_id": "only"})] == "2026-12-08"


def test_canary_skips_failed_builds_and_patches_beta_only(monkeypatch):
    request = Mock(side_effect=[
        {"data": {"items": [{"id": "a", "status": "FAILED"}], "total": 2}},
        {"data": {"items": [{"id": "b", "status": "SUCCEEDED"}], "total": 2}},
        {"data": {"taggedBuilds": {"latest": {"buildId": "z"}, "beta": {"buildId": "b"}}}},
        {"data": {"id": "run"}},
    ])
    monkeypatch.setattr(canary_monitor, "api_json", request)
    monkeypatch.setattr(canary_monitor, "wait_for_run", Mock(return_value={
        "status": "SUCCEEDED", "buildId": "b", "defaultDatasetId": "data",
    }))
    monkeypatch.setattr(canary_monitor, "validate_dataset", Mock(return_value=5))
    state = {}
    canary_monitor.check(Mock(), "owner/actor", state)
    assert request.call_args_list[1].kwargs["params"]["offset"] == 1
    assert request.call_args_list[2].kwargs["json"] == {"taggedBuilds": {"beta": {"buildId": "b"}}}
    assert request.call_args.kwargs["params"]["build"] == "beta"
    assert request.call_args.kwargs["json"]["deduplicate"] is False
    assert request.call_args.kwargs["json"]["deduplicate_across_runs"] is False
    assert request.call_args.kwargs["json"]["max_results"] == 5
    assert state["item_count"] == 5


def test_canary_dataset_checks_duplicate_ids(monkeypatch, ted):
    item = {**normalize_ted(ted).item, "category_tag": "solar_bess"}
    request = Mock(side_effect=[[item], [item, item], []])
    monkeypatch.setattr(canary_monitor, "api_json", request)
    assert canary_monitor.validate_dataset(Mock(), "data") == 1
    with pytest.raises(ValueError, match="duplicate"):
        canary_monitor.validate_dataset(Mock(), "data")
    with pytest.raises(ValueError, match="one to five"):
        canary_monitor.validate_dataset(Mock(), "data")


def test_repair_restricts_paths_and_redacts_secrets(monkeypatch):
    monkeypatch.setenv("APIFY_TOKEN", "known-credential")
    assert "known-credential" not in ai_fixer.redact("error known-credential")
    for file in ("tests/test_actor.py", "../src/main.py", ".github/workflows/autonomous_ops.yml"):
        with pytest.raises(ValueError, match="disallowed"):
            ai_fixer.validated_changes({"edits": [{"path": file, "content": "x = 1"}]})
    key = "src/taxonomy.py"
    original = (ROOT / key).read_text(encoding="utf-8")
    proposal = {"edits": [{"path": key, "content": original + "\n# Repair\n"}]}
    assert set(ai_fixer.validated_changes(proposal)) == {key}


def test_workflow_triggers_and_permissions():
    workflow = yaml.load((ROOT / ".github/workflows/autonomous_ops.yml").read_text(), Loader=yaml.BaseLoader)
    assert workflow["on"] == {"push": {"branches": ["main"]}, "workflow_dispatch": ""}
    assert workflow["concurrency"]["cancel-in-progress"] == "false"
    assert workflow["jobs"]["verify"]["needs"] == "canary"
    assert "secrets." not in str(workflow["jobs"]["verify"])
    assert workflow["jobs"]["publish"]["needs"] == "verify"
    assert workflow["jobs"]["publish"]["permissions"]["contents"] == "write"
