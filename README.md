# Continuously Updated Tender & Award Intelligence

An energy and electrical engineering procurement intelligence monitor for **EPC contractors, power equipment suppliers, and bid teams**. It automatically extracts structured tender and award opportunities from **EU TED** and **UK Find a Tender (FTS)**, then calculates deadline urgency and procurement classifications. Coverage is limited to those two official portals and is not global. This service stays updated as the official portals publish and expose notices; normal publication and processing delays apply.

Use it to track solar PV, BESS, transformers, switchgear, substations, high-voltage cables, and grid projects by buyer country, technical category, and deadline.

## Quick start

Run `<owner>/energy-electrical-tender-intelligence` in Apify Console with this input to find open solar and battery storage tenders in Germany, France, and the UK. Open **Overview** to review the results and follow each official notice link.

```json
{
  "category": "solar_bess",
  "countries": ["DE", "FR", "GB"],
  "sub_categories": ["Solar PV", "BESS"],
  "notice_types": "tender",
  "published_days_back": 7,
  "dedupStoreName": "my-grid-tenders",
  "max_results": 50
}
```

## Input parameters

| Field | Type | Default | Behavior |
| --- | --- | --- | --- |
| `category` | String | `all` | Choose `all`, `solar_bess`, or `electrical_equipment`. |
| `keywords` | String array | `[]` | Add title and description phrases to the built-in matching rules. Keyword-only matches use the `custom` tag. |
| `countries` | String array | `[]` | Filter by the buyer's ISO alpha-2 country code, such as `DE`, `FR`, `ES`, or `GB`. `UK` is an alias for `GB`. Empty includes all supported countries. |
| `sub_categories` | String array | `[]` | Filter matches by their primary technology. Choose `Solar PV`, `BESS`, `Substation & Transformer`, `HV Cables & Grid`, `EV Charging`, or `Other Energy`. Empty includes all six. |
| `notice_types` | String | `both` | Choose `both` for tenders and awards, `tender` for open tenders, or `award` for award results. |
| `published_days_back` | Integer | `7` | Publication lookback of 1 to 60 UTC calendar days, including the current UTC date. |
| `active_only` | Boolean | `false` | Exclude known closed or expired tenders. Award results and tenders with no reported deadline can still appear. |
| `deduplicate_across_runs` | Boolean | `true` | Enables persistent cross-run history only when `dedupStoreName` is non-empty. |
| `deduplicate` | Boolean | `true` | Legacy cross-run switch. Setting either deduplication switch to `false` disables cross-run history. |
| `dedupStoreName` | String | `""` | Optional named Key-Value Store, e.g. `my-grid-tenders`. Persistent cross-run history is enabled only when this value is non-empty and `deduplicate_across_runs` is true. Limited permissions emit a status message and set `cross_run_dedup_applied` to `false`. |
| `max_results` | Integer | `50` | Maximum matching dataset rows, from 1 to 1,000, subject to the run's charge limit. |

## Dataset fields

| Field | Type | Description |
| --- | --- | --- |
| `notice_id` | String | Stable published notice ID with a `TED-` or `FTS-` prefix. Use it as the downstream deduplication or CRM upsert key. |
| `source` | String | Publishing feed, `TED` or `FTS`. |
| `notice_type` | String | `TENDER` for a procurement competition or `AWARD` for an award result. |
| `category_tag` | String | Broad match category, `solar_bess`, `electrical_equipment`, or `custom`. |
| `title` | String | Published notice title, with English preferred where available. |
| `buyer_name` | String or `null` | Published buyer name. |
| `country` | String or `null` | ISO alpha-2 buyer country code. Find a Tender records use `GB`. |
| `published_date` | Date string | Source publication date in `YYYY-MM-DD` format. |
| `deadline_date` | Date string or `null` | Published submission date in `YYYY-MM-DD` format. When TED supplies multiple lot deadlines, the latest is used. |
| `estimated_value` | Number or `null` | Legacy compatibility alias of `estimated_value_amount`; both contain the same parsed published estimate or award amount. Prefer `estimated_value_amount` for new integrations. |
| `currency` | String or `null` | Legacy compatibility alias of `estimated_value_currency`; both contain the same reported ISO 4217 code, such as `EUR` or `GBP`. Prefer `estimated_value_currency` for new integrations. |
| `cpv_codes` | String array | Unique eight-digit Common Procurement Vocabulary codes. |
| `winning_suppliers` | String array | Unique supplier names reported in award notices. Empty when unavailable or for tenders. |
| `official_url` | String | Official publication link for verifying scope, deadlines, value, and amendments. |
| `capacity_spec` | String | Electrical ratings found in titles and descriptions, such as `50 MW; 200 MWh; 110 kV`. Empty when no rating is found. |
| `days_remaining` | Integer or `null` | Legacy compatibility alias of `days_until_deadline`; both hold the same UTC calendar-day difference, with negative values for past dates. Prefer `days_until_deadline` for new integrations. |
| `sub_category` | String | One primary technical category. The classifier checks the title, then descriptions, then CPV codes and uses `Other Energy` when no specific rule matches. |
| `days_until_deadline` | Integer or `null` | Standard UTC calendar-day countdown to the submission deadline; expired notices are negative. It remains equal to the legacy `days_remaining` field for compatibility. |
| `urgency_level` | String | `closed` for past deadlines, `closing_soon` for 0–7 days, `open` for more than 7 days, `unknown` without a deadline. |
| `estimated_value_amount` | Float or `null` | Standard normalized numeric procurement value; mirrors legacy `estimated_value` for compatibility. |
| `estimated_value_currency` | String or `null` | Standard ISO currency code for the parsed value; mirrors legacy `currency` for compatibility. |
| `estimated_value_raw` | String or `null` | Original source amount text when available, preserved beside the normalized amount and currency. |
| `cross_run_dedup_applied` | Boolean | Whether persistent cross-run history was active when this row was emitted. |
| `procurement_category` | String | Keyword category: `grid_equipment`, `epc_construction`, `om_services`, or `other`. |

## Incremental delivery and billing

When `dedupStoreName` is set and both deduplication switches are true, the Actor keeps up to 50,000 notice-state fingerprints in that named Key-Value Store. The Actor applies within-run deduplication by `notice_id`. When retained named-store history is available, previously fingerprinted notice states are skipped on later runs. If named-store access or history operations fail, the Actor degrades to emitting matching rows; those rows can be charged again and `cross_run_dedup_applied` is `false`. Blank `dedupStoreName` disables persistent history.

The Actor checks retained fingerprints before writing a dataset row or attempting a `matched-notice` charge. With per-event pricing enabled, it attempts one charge per newly stored result. For daily incremental monitoring with a populated named store, a typical run often adds only 2–10 matching notices. At the configured event rate, the Apify free account’s $5 monthly usage credit is generally enough for routine daily checks across the month; actual spend depends on new matched notices and the Store’s current event price. Disabling cross-run history allows a notice to be emitted and charged again on a later run. An in-memory set also suppresses repeated `notice_id` values within a run.

With persistent history available, a separate `charge_states.json` ledger stores one entry per `notice_id`. Before charging, the Actor persists `charged: false` with a `charging` status and checks for an existing `charged: true`; after `Actor.charge()` succeeds, it immediately persists `charged: true`. A prior `charging` or `charge_unknown` entry is treated as uncertain and is not charged again. When the named store is unavailable, the Actor emits and attempts billing without this persistent ledger.

Dataset writes, history writes, ledger writes, and charges are separate Apify operations; there is no atomic transaction spanning them. A crash after persisting charge intent but before the charge can leave an event uncharged, while a charge exception or a failed final ledger write leaves its outcome uncertain. The ledger records charge intent and treats unresolved states conservatively to reduce repeat-charge risk. A failed dataset push rolls back its fingerprint when possible. Deduplicate downstream on `notice_id` and retain run IDs for replay.

## Automation & Webhook Integration

- **n8n**. Add a daily Schedule Trigger, then use Apify **Run Actor** with **Wait for finish** enabled. On `SUCCEEDED`, pass the returned `defaultDatasetId` to **Get Dataset Items**. Send new rows to Slack, aggregate them into an email digest, or upsert CRM records by `notice_id`. [Apify n8n integration](https://docs.apify.com/integrations/n8n)
- **Make**. Run an Apify **Run an Actor** module on a daily scenario schedule with synchronous execution enabled. Use the run's default dataset ID in **Get Dataset Items**, then route rows to Slack, Email, or your CRM. [Apify Make integration](https://docs.apify.com/integrations/make)
- **Webhook delivery**. If Apify owns the daily schedule, attach an `ACTOR.RUN.SUCCEEDED` webhook to the scheduled task and point it at your n8n Webhook or Make Custom Webhook URL. Use `eventData.actorRunId` to retrieve that run's dataset items. Skip notifications for an empty dataset. [Apify webhook events](https://docs.apify.com/integrations/webhooks/events)

### Python daily run and Slack digest

Install `apify-client>=2.5,<3` for this example. Set `APIFY_TOKEN`, `APIFY_ACTOR_ID` to your deployed Actor ID or `owner/actor-name`, and `SLACK_WEBHOOK_URL` in your scheduler's secret store. Run the script once a day from cron or Task Scheduler.

```python
import json
import os
from urllib.request import Request, urlopen

from apify_client import ApifyClient

client = ApifyClient(os.environ["APIFY_TOKEN"])
run = client.actor(os.environ["APIFY_ACTOR_ID"]).call(run_input={
    "countries": ["DE", "GB"],
    "sub_categories": ["Solar PV", "BESS"],
    "notice_types": "tender",
    "published_days_back": 7,
    "deduplicate_across_runs": True,
    "max_results": 10,
})
if not run or run["status"] != "SUCCEEDED":
    raise SystemExit("Apify run did not succeed")

dataset_id = run["defaultDatasetId"]
rows = list(client.dataset(dataset_id).iterate_items())
if rows:
    lines = [f"{row['sub_category']}: {row['title']} — {row['official_url']}" for row in rows]
    message = "New energy tenders\n" + "\n".join(lines)
    request = Request(
        os.environ["SLACK_WEBHOOK_URL"],
        data=json.dumps({"text": message, "mrkdwn": False}).encode("utf-8"),
        headers={"Content-Type": "application/json"},
        method="POST",
    )
    print(f"Apify run {run['id']}, dataset {dataset_id}", flush=True)
    with urlopen(request, timeout=15) as response:
        response.read()
```

API and MCP consumers can run the Actor by its Store ID with the same JSON input and retrieve rows from the run's `defaultDatasetId`. [Apify Python client](https://docs.apify.com/api/client/python/docs) · [Apify MCP documentation](https://docs.apify.com/mcp)

## Official data sources

- **EU Tenders Electronic Daily (TED)**. Procurement notices from the Publications Office of the European Union. Check the TED legal notice for terms of reuse. [TED Search API](https://docs.ted.europa.eu/api/latest/search.html) · [TED legal notice](https://ted.europa.eu/en/legal-notice)
- **UK Find a Tender**. Official Open Contracting Data Standard (OCDS) release packages. Contains public sector information licensed under the Open Government Licence v3.0. [GOV.UK open contracting data](https://www.gov.uk/government/publications/open-contracting) · [Open Government Licence](https://www.nationalarchives.gov.uk/doc/open-government-licence/version/3/)

Both source feeds are public. See the [live verification sample](sample_verification.md) for examples from the two portals.

## Local development and publishing

```bash
python -m venv .venv
# Activate the virtual environment before installing.
python -m pip install -r requirements.txt
python -m pytest -q
python -m src
```

Place custom local input in `storage/key_value_stores/default/INPUT.json` or run through the Apify CLI with `apify run`. Publish a reviewed build with `apify push --build-tag latest`. In Apify Console, configure `matched-notice` as the only paid event and leave Actor start and default dataset item charges at zero. [Apify pay-per-event pricing](https://docs.apify.com/platform/actors/monetize/pay-per-event)

## Canary monitoring

Use a candidate build tag for repository builds so the Store's `latest` remains the reviewed release. The GitHub workflow selects the latest successful Apify build, updates the `beta` tag, and checks a 14-day run for up to five unique, schema-valid rows. The canary disables cross-run history with both switches, so regular deliveries cannot suppress its test results. Feed outages, limited source coverage, or charge limits can affect the row count.

The workflow runs on pushes to `main` and manual dispatches. To run a six-hour smoke check, point an external scheduler at the GitHub workflow dispatch endpoint for `autonomous_ops.yml` with `{"ref":"main"}` and a token with Actions write access. GitHub serializes concurrent runs. [GitHub workflow dispatch API](https://docs.github.com/en/rest/actions/workflows#create-a-workflow-dispatch-event)

Configure `APIFY_TOKEN`, `APIFY_ACTOR_ID`, `TELEGRAM_BOT_TOKEN`, `TELEGRAM_CHAT_ID`, and `GEMINI_API_KEY` as GitHub Actions secrets. Set `GEMINI_MODEL` as a repository variable to override the default. On a repairable failure, the workflow can send redacted run logs and relevant source to Gemini, run tests in a separate job, and push verified changes to an `autofix/<run-id>-<attempt>` branch for review. Telegram reports the outcome.

## Sample Output

Redacted illustrative tender record. It includes the deadline countdown and procurement category alongside the original notice fields.

```json
{
  "notice_id": "TED-104821-2026",
  "source": "TED",
  "notice_type": "TENDER",
  "category_tag": "electrical_equipment",
  "title": "Transformer replacement and substation upgrade",
  "buyer_name": "Regional Grid Authority",
  "country": "DE",
  "published_date": "2026-12-10",
  "deadline_date": "2027-01-15",
  "estimated_value": 2750000.0,
  "currency": "EUR",
  "cpv_codes": ["31170000", "45317200"],
  "winning_suppliers": [],
  "official_url": "https://ted.europa.eu/en/notice/-/detail/104821-2026",
  "capacity_spec": "40 MVA; 110 kV",
  "days_remaining": 36,
  "sub_category": "Substation & Transformer",
  "days_until_deadline": 36,
  "urgency_level": "open",
  "procurement_category": "grid_equipment",
  "estimated_value_amount": 2750000.0,
  "estimated_value_currency": "EUR",
  "estimated_value_raw": "2750000",
  "cross_run_dedup_applied": true
}
```

## No-code scheduled monitoring

1. Create a daily Actor run in **Apify Schedule** with the countries, notice types, and technical categories you need.
2. Set a custom `dedupStoreName`, such as `my-grid-tenders`, in the scheduled task input. Later runs then emit only new notices or core deadline/status changes.
3. Attach an Apify `ACTOR.RUN.SUCCEEDED` webhook to a Slack, Feishu, Make, or n8n webhook URL. Use the run ID to fetch its Dataset items and route the new notices to your procurement workflow.

## MCP & AI Agent Integration

Install this Actor as a remote MCP server in Claude Code:

```bash
claude mcp add --transport http energy-electrical-tender-intelligence "https://mcp.apify.com?tools=lingfong/energy-electrical-tender-intelligence"
```

For other MCP clients, add this remote server configuration:

```json
{
  "mcpServers": {
    "energy-electrical-tender-intelligence": {
      "type": "http",
      "url": "https://mcp.apify.com?tools=lingfong/energy-electrical-tender-intelligence"
    }
  }
}
```

This Actor runs in `Limited permissions` mode. External AI agents can call it directly without an Apify account using prepaid credentials through Apify AGI (x402 USDC, MPP, or Skyfire); usage is billed automatically per event.
