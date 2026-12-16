# Energy Electrical Tender Intelligence

**[Open in Apify Store](https://apify.com/lingfong/energy-electrical-tender-intelligence)** · **[View source on GitHub](https://github.com/HeyBanana410/energy-electrical-tender-intelligence)**

## What this Actor does

Find and monitor public tenders and award notices for energy and electrical work, including solar PV, battery storage, transformers, switchgear, substations and high-voltage cables. The Actor queries Tenders Electronic Daily (TED) and UK Find a Tender (FTS) and produces one dataset with links to the original notices.

## Why use it

- Extract buyer, country, CPV codes, deadline, available amount and currency, and published award suppliers into a consistent record.
- Filter by buyer country, tender or award, publication window, active status, category and technical sub-category. Add keyword phrases for specialist equipment or project terminology.
- Suppress repeated notice IDs within a run. Reuse an accessible named store for cross-run notice history and a separate billing ledger.

## Example output

![Energy Electrical Tender Intelligence dataset table from a successful Apify run](https://api.apify.com/v2/key-value-stores/rcckjwFRsuqfHjYmn/records/tender-output.png?signature=185mKBayjqu0BirV1TYLB)

[Repository PNG](assets/output-example.png)

This row comes from a successful local Actor run against the public feeds on December 16, 2026 UTC. The title, buyer, notice ID and notice URL were replaced for the example. The deadline, amount and classification fields are from the actual result.

```json
{
  "notice_id": "TED-000000-2026",
  "source": "TED",
  "notice_type": "TENDER",
  "title": "Example electrical procurement notice",
  "buyer_name": "Example public buyer",
  "country": "DE",
  "published_date": "2026-12-16",
  "deadline_date": "2027-01-12",
  "estimated_value": 1150000,
  "currency": "EUR",
  "estimated_value_amount": 1150000,
  "estimated_value_currency": "EUR",
  "estimated_value_raw": "1150000.00",
  "cpv_codes": [
    "45311200"
  ],
  "winning_suppliers": [],
  "official_url": "https://ted.europa.eu/",
  "capacity_spec": "2.000 kVA",
  "days_remaining": 27,
  "days_until_deadline": 27,
  "procurement_category": "grid_equipment",
  "urgency_level": "open",
  "category_tag": "electrical_equipment",
  "sub_category": "Substation & Transformer",
  "cross_run_dedup_applied": false
}
```

- **Deadline.** `deadline_date` is the selected deadline's source-offset calendar date, in `YYYY-MM-DD`. It omits the time and offset. The parser keeps a supplied offset and assumes UTC when none is supplied. `days_until_deadline` compares UTC calendar dates. Awards and tenders with no usable deadline have null date and countdown fields. Verify the exact deadline and time zone on the official notice.
- **Value.** `estimated_value_amount` is the parsed numeric amount. `estimated_value_currency` contains the source currency code when usable. `estimated_value_raw` is an available source amount string, here `"1150000.00"`. It can be null even when the numeric amount is valid. `estimated_value` and `currency` are compatibility aliases. Award amounts may use reported result or contract values when the estimate is missing.

## How to run

![Energy Electrical Tender Intelligence default Input in Apify Console](https://api.apify.com/v2/key-value-stores/rcckjwFRsuqfHjYmn/records/tender-input.png?signature=3rgM2L7LHXwN0G8K4Ocw)

[Repository PNG](assets/input-example.png)

Open the Actor in Apify Store and start with an empty JSON input.

```json
{}
```

By default it checks both portals for tenders and awards in the latest seven UTC calendar days, returning up to 50 matching rows. For a smaller API trial, set `"max_results": 5`. For ongoing monitoring, configure a daily schedule and reuse a `dedupStoreName` with both deduplication switches enabled.

## Use cases

- **EPC bid teams.** Shortlist solar, storage and substation tenders, then verify lot requirements and exact closing times on the official portals.
- **Equipment suppliers.** Filter by technical category and buyer country to identify transformer, switchgear and HV cable opportunities.
- **Business development.** Track published award values and suppliers for account planning and competitor research.

## Coverage and limitations

| Supported portal | Region | Notice types |
| --- | --- | --- |
| TED | EU procurement published in TED, plus other buyer countries represented in the feed | Standard, social and design contract notices and corresponding award notices |
| Find a Tender | United Kingdom (`GB`) | Tender releases, updates and amendments, plus award and contract releases and updates. Cancellation-tagged releases are skipped. |

The Actor checks the feeds each time it runs. In the daily monitoring example, it checks **once per day** with an overlapping seven-day search window. Publication or indexing delays affect when a notice appears. National portals, private procurements and notice types outside the table are outside coverage.

Within-run deduplication uses the source-prefixed `notice_id`. Cross-run delivery deduplication uses a fingerprint that captures the notice ID, deadline date and notice type. It requires `deduplicate: true`, `deduplicate_across_runs: true`, and an accessible named KV Store. Cloud runs also use the associated request queue to lock history updates. Without usable history, matching rows can recur.

The code is open source under the [MIT License](https://github.com/HeyBanana410/energy-electrical-tender-intelligence/blob/main/LICENSE). TED data is published by the Publications Office of the European Union. Find a Tender contains UK public sector information under the Open Government Licence v3.0, except where otherwise stated. [TED reuse terms](https://ted.europa.eu/en/legal-notice) · [UK Open Government Licence](https://www.nationalarchives.gov.uk/doc/open-government-licence/version/3/)

## Pricing

`matched-notice` is the paid event. The Actor attempts it after successfully writing a matching row, subject to the charge limit and any available billing history. The currently listed tiers range from **$0.0105 to $0.015 per charged notice**. **A zero-result run has $0 in Actor event charges** under the current Store configuration, which has no paid start event.

With usable named storage, billing is keyed by `notice_id`, separately from delivery history. A retained charged or uncertain intent suppresses another charge attempt, so a revised deadline can be delivered without a second charge. History fallback, eviction and store resets can allow repeat charges. See the pricing guide for interruption and retry behavior. [Apify Store](https://apify.com/lingfong/energy-electrical-tender-intelligence)

## Integrations

Install `apify-client>=2.5,<3` and provide `APIFY_TOKEN` through your shell or scheduler's secret settings. The scripts use `YOUR_APIFY_TOKEN` as the placeholder. The fetch example accepts `DATASET_ID` or reads the default dataset of the latest successful run visible to your token.

- [Run a small search](https://github.com/HeyBanana410/energy-electrical-tender-intelligence/blob/main/examples/basic_run.py)
- [Fetch a dataset preview](https://github.com/HeyBanana410/energy-electrical-tender-intelligence/blob/main/examples/fetch_dataset.py)
- [Schedule daily monitoring with named history](https://github.com/HeyBanana410/energy-electrical-tender-intelligence/blob/main/examples/scheduled_monitoring.py)

For n8n or Make, schedule a run, wait for `SUCCEEDED`, then fetch items using `defaultDatasetId`. Use the source-prefixed `notice_id` to upsert into a CRM or alert queue. Apify Schedules can also send an `ACTOR.RUN.SUCCEEDED` webhook so the downstream workflow can retrieve the run. [Webhook events](https://docs.apify.com/integrations/webhooks/events) · [Apify MCP endpoint](https://mcp.apify.com?tools=lingfong/energy-electrical-tender-intelligence)

- [Input schema](https://github.com/HeyBanana410/energy-electrical-tender-intelligence/blob/main/docs/input-schema.md)
- [Output schema and field semantics](https://github.com/HeyBanana410/energy-electrical-tender-intelligence/blob/main/docs/output-schema.md)
- [Data sources and attribution](https://github.com/HeyBanana410/energy-electrical-tender-intelligence/blob/main/docs/data-sources.md)
- [Coverage and limitations](https://github.com/HeyBanana410/energy-electrical-tender-intelligence/blob/main/docs/limitations.md)
- [Pricing and charge recovery](https://github.com/HeyBanana410/energy-electrical-tender-intelligence/blob/main/docs/pricing.md)
