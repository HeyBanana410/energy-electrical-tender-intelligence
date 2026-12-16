# Demonstration. Schedule once daily using cron or Apify Schedules with this input.
# Reuse the same named key-value store and keep both dedup switches enabled.
# The cloud run also needs access to the associated request queue for locking.
# If named history cannot be used, notices can be emitted and charged again.

import os

from apify_client import ApifyClient


def main() -> None:
    token = os.environ.get("APIFY_TOKEN", "").strip()
    if not token or token == "YOUR_APIFY_TOKEN":
        raise SystemExit("Set APIFY_TOKEN to your own Apify API token (placeholder: YOUR_APIFY_TOKEN).")

    client = ApifyClient(token)
    run_input = {
        "category": "electrical_equipment",
        "countries": ["DE", "FR", "GB"],
        "notice_types": "tender",
        "published_days_back": 7,
        "max_results": 25,
        "deduplicate": True,
        "deduplicate_across_runs": True,
        "dedupStoreName": "daily-energy-tender-monitor",
    }
    run = client.actor("lingfong/energy-electrical-tender-intelligence").call(run_input=run_input)
    if run is None:
        raise SystemExit("Apify did not return run information.")
    print(f"run_id: {run['id']}")
    print(f"status: {run['status']}")
    if run["status"] != "SUCCEEDED":
        raise SystemExit("Check the run log in Apify Console.")
    print(f"dataset_id: {run['defaultDatasetId']}")


if __name__ == "__main__":
    main()
