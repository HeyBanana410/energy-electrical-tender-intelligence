import asyncio
from collections import deque
from collections.abc import Iterator
from contextlib import asynccontextmanager
from dataclasses import dataclass
from datetime import date, datetime, time, timedelta, timezone
from heapq import nsmallest
from uuid import uuid4
import hashlib
import json

from apify import Actor

from .fetchers import eu_ted, uk_fts
from .normalizer import country_code, iso_day, normalize_fts, normalize_ted
from .taxonomy import SUB_CATEGORIES, categorize, classify_sub_category

UTC = timezone.utc
EVENT = "matched-notice"
HISTORY_STORE = "energy-electrical-tender-intelligence"
HISTORY_KEY = "processed_notices.json"
HISTORY_DAYS = 90
HISTORY_CAPACITY = 50_000
LEASE_SECONDS = 120


@dataclass(frozen=True)
class Settings:
    category: str = "all"
    keywords: tuple[str, ...] = ()
    countries: frozenset[str] = frozenset()
    notice_types: str = "both"
    published_days_back: int = 7
    active_only: bool = False
    deduplicate: bool = True
    max_results: int = 50
    sub_categories: frozenset[str] = frozenset()
    deduplicate_across_runs: bool = True
    dedupStoreName: str = ""

    @classmethod
    def from_input(cls, raw: dict) -> "Settings":
        if not isinstance(raw, dict):
            raise ValueError("Actor input must be an object")
        settings = cls()
        values = {}
        for name, allowed in (("category", ("all", "solar_bess", "electrical_equipment")),
                              ("notice_types", ("both", "tender", "award"))):
            value = raw.get(name, getattr(settings, name))
            if value not in allowed:
                raise ValueError(f"Invalid {name}")
            values[name] = value
        for name, maximum in (("published_days_back", 60), ("max_results", 1000)):
            value = raw.get(name, getattr(settings, name))
            if type(value) is not int or not 1 <= value <= maximum:
                raise ValueError(f"{name} must be an integer from 1 to {maximum}")
            values[name] = value
        for name in ("active_only", "deduplicate", "deduplicate_across_runs"):
            value = raw.get(name, getattr(settings, name))
            if not isinstance(value, bool):
                raise ValueError(f"{name} must be a boolean")
            values[name] = value
        store_name = raw.get("dedupStoreName", "")
        if not isinstance(store_name, str):
            raise ValueError("dedupStoreName must be a string")
        values["dedupStoreName"] = store_name.strip()
        for name in ("keywords", "countries"):
            value = raw.get(name, [])
            if not isinstance(value, list) or not all(isinstance(entry, str) for entry in value):
                raise ValueError(f"{name} must be an array of strings")
            values[name] = tuple(dict.fromkeys(entry.strip() for entry in value if entry.strip()))
        countries = []
        for entry in values["countries"]:
            code = country_code(entry)
            if len(entry) != 2 or not code:
                raise ValueError(f"Unknown alpha-2 country code: {entry}")
            countries.append(code)
        values["countries"] = frozenset(countries)
        sub_categories = raw.get("sub_categories", [])
        if not isinstance(sub_categories, list) or any(
            entry not in SUB_CATEGORIES for entry in sub_categories
        ):
            raise ValueError("sub_categories must be an array of supported technical sub-categories")
        values["sub_categories"] = frozenset(sub_categories)
        return cls(**values)


def matching_notices(settings: Settings, now: datetime) -> Iterator[dict]:
    today = now.astimezone(UTC).date()
    start = today - timedelta(days=settings.published_days_back - 1)
    sources = [(eu_ted.fetch_notices(start, today, settings.category, settings.keywords,
                                    settings.notice_types), normalize_ted)]
    if not settings.countries or "GB" in settings.countries:
        # OCDS stages=tender,award returns zero results in v1.0. Filtering
        # returned tags also preserves notices that carry multiple stage tags.
        sources.append((uk_fts.fetch_notices(datetime.combine(start, time.min, UTC), now),
                        normalize_fts))
    pending = deque(sources)
    try:
        while pending:
            records, normalize = pending.popleft()
            row = next(records, None)
            if row is None:
                continue
            pending.append((records, normalize))
            notice = normalize(row, today=today)
            if not notice:
                continue
            item = notice.item
            if not start <= date.fromisoformat(item["published_date"]) <= today:
                continue
            if settings.countries and item["country"] not in settings.countries:
                continue
            stage = item["notice_type"].lower()
            if settings.notice_types not in {"both", stage}:
                continue
            if stage == "tender" and (settings.active_only or settings.notice_types == "tender"):
                if notice.closed or (notice.deadline and notice.deadline < now):
                    continue
            tag = categorize(notice.texts, item["cpv_codes"], settings.category, settings.keywords)
            if not tag:
                continue
            sub_category = classify_sub_category(item["title"], notice.texts, item["cpv_codes"])
            if settings.sub_categories and sub_category not in settings.sub_categories:
                continue
            yield {**item, "category_tag": tag, "sub_category": sub_category}
    finally:
        for records, _ in sources:
            records.close()


def trim_history(history: dict[str, str]) -> None:
    excess = len(history) - HISTORY_CAPACITY
    if excess > 0:
        # Dates sort oldest first. For the same date, evict earlier insertions first.
        for notice_id in nsmallest(excess, history, key=history.__getitem__):
            del history[notice_id]


def prune_history(raw: object, today: date) -> dict[str, str]:
    cutoff = today - timedelta(days=HISTORY_DAYS - 1)
    history = {
        key: day.isoformat() for key, value in raw.items()
        if isinstance(key, str) and isinstance(value, str)
        and (day := iso_day(value)) is not None and day >= cutoff
    } if isinstance(raw, dict) else {}
    trim_history(history)
    return history


async def history_queue(actor, history_name: str):
    client = actor.apify_client
    metadata = await client.request_queues().get_or_create(name=f"{history_name}-lock")
    queue = client.request_queue(metadata["id"], client_key=uuid4().hex)
    await queue.add_request({"url": "https://api.apify.com/", "uniqueKey": "notice-history-lock"})
    return queue


@asynccontextmanager
async def history_lock(queue):
    if queue is None:
        yield
        return
    async with asyncio.timeout(LEASE_SECONDS + 30):
        while True:
            result = await queue.list_and_lock_head(lock_secs=LEASE_SECONDS, limit=1)
            if result["items"]:
                request_id = result["items"][0]["id"]
                break
            await asyncio.sleep(1)
    try:
        async with asyncio.timeout(LEASE_SECONDS - 10):
            yield
    finally:
        await queue.delete_request_lock(request_id)


async def run(actor, settings: Settings, now: datetime) -> int:
    today = now.astimezone(UTC).date()
    recorded_on = today.isoformat()
    # Either switch can opt out, including legacy inputs with deduplicate=false.
    persistent_history = bool(settings.dedupStoreName) and settings.deduplicate and settings.deduplicate_across_runs
    # A Store Actor may run for different customer accounts. Keep histories
    # scoped to the run user even if credentials can see shared storages.
    cloud_history = persistent_history and actor.is_at_home()
    user_id = actor.configuration.user_id if cloud_history else None
    history_name = settings.dedupStoreName
    store = None
    cross_run_dedup_applied = False
    dedup_failure = None
    if persistent_history:
        try:
            store = await actor.open_key_value_store(name=history_name)
        except Exception as exc:
            actor.log.warning("Named dedup store unavailable; emitting all results: %s", exc)
            dedup_failure = str(exc)
    queue = None
    if cloud_history and store is not None:
        try:
            queue = await history_queue(actor, history_name)
        except Exception as exc:
            actor.log.warning("Could not acquire named-store history lock: %s", exc)
            dedup_failure = str(exc)
            store = None
    seen = set()
    if store is not None:
        try:
            async with history_lock(queue):
                raw = await store.get_value(HISTORY_KEY)
                history = prune_history(raw, today)
                seen.update(history)
                if raw is not None and history != raw:
                    await store.set_value(HISTORY_KEY, history)
        except Exception as exc:
            actor.log.warning("Named dedup store unavailable; emitting all results: %s", exc)
            dedup_failure = str(exc)
            store = None
    cross_run_dedup_applied = store is not None
    if persistent_history and not cross_run_dedup_applied:
        await actor.set_status_message(f"Cross-run deduplication unavailable; emitting all results. Reason: {dedup_failure or 'named store read failed'}")
    written = 0
    seen_notice_ids = set()
    matches = matching_notices(settings, now)
    try:
        while written < settings.max_results:
            # Network pagination uses requests. Keep it off the SDK event loop.
            item = await asyncio.to_thread(next, matches, None)
            if item is None:
                break
            notice_id = item["notice_id"]
            if notice_id in seen_notice_ids:
                continue
            fingerprint = hashlib.sha256(json.dumps([notice_id, item.get("deadline_date"), item.get("notice_type"), item.get("status")], sort_keys=True).encode()).hexdigest()
            if fingerprint in seen:
                seen_notice_ids.add(notice_id)
                continue
            if actor.get_charging_manager().compute_push_data_limit(
                1, EVENT, is_default_dataset=True,
            ) < 1:
                actor.log.info("Remaining charge limit reached")
                break
            history = {}
            async with history_lock(queue):
                charge_states = None
                if store is not None:
                    try:
                        history = await store.get_value(HISTORY_KEY) or {}
                        if not isinstance(history, dict):
                            history = {}
                        if fingerprint in history:
                            seen.add(fingerprint)
                            seen_notice_ids.add(notice_id)
                            continue
                    except Exception as exc:
                        actor.log.warning("Could not read named dedup store; emitting results: %s", exc)
                        await actor.set_status_message(f"Cross-run deduplication unavailable; emitting all results. Reason: {exc}")
                        cross_run_dedup_applied = False
                        store = None
                if store is not None:
                    try:
                        history[fingerprint] = recorded_on
                        trim_history(history)
                        await store.set_value(HISTORY_KEY, history)
                    except Exception as exc:
                        actor.log.warning("Could not write named dedup store: %s", exc)
                        await actor.set_status_message(f"Cross-run deduplication history save failed; emitting without persistent deduplication. Reason: {exc}")
                        cross_run_dedup_applied = False
                        store = None
                item["cross_run_dedup_applied"] = cross_run_dedup_applied
                try:
                    await actor.push_data(item)
                except Exception:
                    if store is not None:
                        try:
                            history.pop(fingerprint, None)
                            await store.set_value(HISTORY_KEY, history)
                        except Exception as rollback_exc:
                            actor.log.warning("Could not roll back un-emitted dedup history: %s", rollback_exc)
                    raise
                seen.add(fingerprint)
                seen_notice_ids.add(notice_id)
                written += 1
                if store is not None:
                    try:
                        charge_states = await store.get_value("charge_states.json") or {}
                        if not isinstance(charge_states, dict):
                            charge_states = {}
                        state = charge_states.get(notice_id)
                        if not isinstance(state, dict):
                            state = {}
                        # A persisted in-flight state means the previous run may
                        # have reached Apify billing before it was interrupted.
                        # Treat it as uncertain and never send the charge twice.
                        if state.get("charged") is True or state.get("status") == "charged":
                            if state.get("charged") is not True:
                                # Migrate ledger entries written by the prior
                                # status-only format without recharging them.
                                state["charged"] = True
                                charge_states[notice_id] = state
                                await store.set_value("charge_states.json", charge_states)
                            actor.log.info("Skipping repeat charge for %s (already charged)", notice_id)
                            continue
                        if state.get("status") in {"pending", "charging", "charge_unknown"}:
                            actor.log.info("Skipping repeat charge for %s (%s)", notice_id, state.get("status"))
                            continue
                        charge_states.pop(notice_id, None)
                        charge_states[notice_id] = {
                            "fingerprint": fingerprint, "charged": False, "status": "charging",
                        }
                        while len(charge_states) > HISTORY_CAPACITY:
                            charge_states.pop(next(iter(charge_states)))
                        # Persist the intent before calling the billing service,
                        # so an interrupted run cannot blindly retry the charge.
                        await store.set_value("charge_states.json", charge_states)
                    except Exception as exc:
                        actor.log.warning("Could not persist charge intent for %s; skipping charge: %s", notice_id, exc)
                        continue
            try:
                await actor.charge(event_name=EVENT)
                if store is not None:
                    charge_states[notice_id]["charged"] = True
                    charge_states[notice_id]["status"] = "charged"
                    try:
                        await store.set_value("charge_states.json", charge_states)
                    except Exception as exc:
                        actor.log.warning("Could not persist charged state for %s: %s", notice_id, exc)
            except Exception:
                if store is not None:
                    charge_states[notice_id]["status"] = "charge_unknown"
                    try:
                        await store.set_value("charge_states.json", charge_states)
                    except Exception as exc:
                        actor.log.warning("Could not persist uncertain charge state for %s: %s", notice_id, exc)
                actor.log.warning("Could not charge %s", notice_id, exc_info=True)
    finally:
        # A cancelled caller can leave a synchronous search in its worker thread.
        if not matches.gi_running:
            matches.close()
    return written


async def main() -> None:
    async with Actor:
        actor_input = await Actor.get_input()
        settings = Settings.from_input({} if actor_input is None else actor_input)
        written = await run(Actor, settings, datetime.now(UTC))
        Actor.log.info("Wrote %s matched notices", written)
