import argparse
import json
import os
import time
from pathlib import Path
from urllib.parse import quote

import requests
from jsonschema import Draft7Validator, FormatChecker

API = "https://api.apify.com/v2"
SCHEMA = Path(__file__).resolve().parents[1] / ".actor" / "dataset_schema.json"
TERMINAL = {"SUCCEEDED", "FAILED", "TIMED-OUT", "ABORTED"}
RUN_TIMEOUT_SECONDS = 480


def notify(message: str) -> None:
    token, chat = os.getenv("TELEGRAM_BOT_TOKEN"), os.getenv("TELEGRAM_CHAT_ID")
    if not token or not chat:
        print("Telegram notification skipped because credentials are missing")
        return
    try:
        response = requests.post(
            f"https://api.telegram.org/bot{token}/sendMessage",
            json={"chat_id": chat, "text": message}, timeout=15,
        )
        if not response.ok or not response.json().get("ok"):
            print(f"Telegram notification failed (HTTP {response.status_code})")
    except (requests.RequestException, ValueError):
        print("Telegram notification failed")


def apify_session() -> requests.Session:
    token = os.environ["APIFY_TOKEN"]
    session = requests.Session()
    session.headers["Authorization"] = f"Bearer {token}"
    return session


def api_json(session: requests.Session, method: str, path: str, **kwargs):
    response = session.request(method, f"{API}/{path}", timeout=(10, 30), **kwargs)
    response.raise_for_status()
    return response.json()


def latest_successful_build(session: requests.Session, actor_path: str) -> dict:
    offset = 0
    while True:
        page = api_json(session, "GET", f"{actor_path}/builds",
                        params={"desc": "true", "limit": 100, "offset": offset})["data"]
        for build in page["items"]:
            if build["status"] == "SUCCEEDED":
                return build
        offset += len(page["items"])
        if not page["items"] or offset >= page["total"]:
            raise RuntimeError("No SUCCEEDED Apify build found")


def wait_for_run(session: requests.Session, run_id: str) -> dict:
    deadline = time.monotonic() + RUN_TIMEOUT_SECONDS + 45
    while time.monotonic() < deadline:
        run = api_json(session, "GET", f"actor-runs/{run_id}")["data"]
        if run["status"] in TERMINAL:
            return run
        time.sleep(5)
    raise TimeoutError("Canary did not reach a terminal state")


def validate_dataset(session: requests.Session, dataset_id: str) -> int:
    items = api_json(session, "GET", f"datasets/{dataset_id}/items", params={"limit": 6})
    if not isinstance(items, list) or not 1 <= len(items) <= 5:
        raise ValueError("Expected one to five matched notices")
    schema = json.loads(SCHEMA.read_text(encoding="utf-8"))["fields"]
    validator = Draft7Validator(schema, format_checker=FormatChecker())
    for item in items:
        error = next(validator.iter_errors(item), None)
        if error:
            field = ".".join(map(str, error.absolute_path)) or "<item>"
            raise ValueError(f"Dataset item violates {error.validator} at {field}")
    if len({item["notice_id"] for item in items}) != len(items):
        raise ValueError("Canary dataset contains duplicate notice IDs")
    return len(items)


def check(session: requests.Session, actor_id: str, state: dict) -> None:
    actor_path = f"actors/{quote(actor_id.replace('/', '~'), safe='~')}"
    build = latest_successful_build(session, actor_path)
    state["build_id"] = build["id"]
    tagged = api_json(session, "PUT", actor_path,
                      json={"taggedBuilds": {"beta": {"buildId": build["id"]}}})["data"]
    if tagged["taggedBuilds"]["beta"]["buildId"] != build["id"]:
        raise RuntimeError("Apify did not confirm the beta tag")
    started = api_json(
        session, "POST", f"{actor_path}/runs",
        params={"build": "beta", "timeout": RUN_TIMEOUT_SECONDS},
        json={"max_results": 5, "deduplicate_across_runs": False,
              "deduplicate": False, "published_days_back": 14},
    )["data"]
    state["run_id"] = started["id"]
    completed = wait_for_run(session, started["id"])
    state["run_status"] = completed["status"]
    if completed.get("buildId") != build["id"]:
        raise RuntimeError("The run did not use the selected beta build")
    if completed["status"] != "SUCCEEDED":
        state["repairable"] = completed["status"] in {"FAILED", "TIMED-OUT"}
        raise RuntimeError(f"Apify run ended with {completed['status']}")
    try:
        state["item_count"] = validate_dataset(session, completed["defaultDatasetId"])
    except ValueError:
        state["repairable"] = True
        raise


def main() -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument("--state", type=Path, default=Path(".canary-state.json"))
    args = parser.parse_args()
    state = {"ok": False, "repairable": False}
    try:
        with apify_session() as session:
            check(session, os.environ["APIFY_ACTOR_ID"], state)
        state["ok"] = True
        summary = f"Beta canary passed with {state['item_count']} matched notices."
    except requests.HTTPError as error:
        status = error.response.status_code if error.response is not None else "unknown"
        summary = f"Beta canary failed with Apify HTTP {status}."
    except (KeyError, TimeoutError, RuntimeError, ValueError, requests.RequestException) as error:
        summary = f"Beta canary failed ({type(error).__name__})."
        if type(error) in {RuntimeError, ValueError}:
            summary = str(error)
    state["summary"] = summary
    args.state.write_text(json.dumps(state, indent=2), encoding="utf-8")
    run_id = state.get("run_id")
    message = f"{summary}\nhttps://console.apify.com/actors/runs/{run_id}" if run_id else summary
    print(message)
    notify(message)
    return 0 if state["ok"] else 1


if __name__ == "__main__":
    raise SystemExit(main())
