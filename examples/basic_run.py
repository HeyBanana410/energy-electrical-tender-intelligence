"""Find recent TED and UK Find a Tender notices with a small result limit."""

import os

from apify_client import ApifyClient


def main() -> None:
    token = os.environ.get("APIFY_TOKEN", "").strip()
    if not token or token == "YOUR_APIFY_TOKEN":
        raise SystemExit("Set APIFY_TOKEN to your own Apify API token (placeholder: YOUR_APIFY_TOKEN).")

    client = ApifyClient(token)
    run = client.actor("lingfong/energy-electrical-tender-intelligence").call(run_input={"max_results": 5})
    if run is None:
        raise SystemExit("Apify did not return run information.")
    print(f"run_id: {run['id']}")
    print(f"status: {run['status']}")
    if run["status"] != "SUCCEEDED":
        raise SystemExit("Check the run log in Apify Console.")
    print(f"dataset_id: {run['defaultDatasetId']}")


if __name__ == "__main__":
    main()
