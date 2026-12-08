# Energy & Electrical Tender Intelligence

Find public procurement opportunities and contract award results for **Solar PV, battery energy storage systems (BESS), transformers, switchgear, substations, high-voltage cable, grid connections and M&E**. This Python Apify Actor searches **EU Tenders Electronic Daily (TED)** and **UK Find a Tender (OCDS)**, converts the results into one dataset, and links each row to the issuing portal.

Use it for supplier prospecting, bid qualification, competitor tracking, solar and grid infrastructure pipelines, and procurement alerts. Matching combines Common Procurement Vocabulary (CPV) families with multilingual notice titles and descriptions. Award rows include supplier names when published.

## Inputs

| Field | Type | Default | Behavior |
| --- | --- | --- | --- |
| `category` | String | `all` | Choose `all`, `solar_bess` or `electrical_equipment`. |
| `keywords` | String array | `[]` | Add phrase matches to the selected built-in rules. A row found only by an added phrase has the `custom` tag. |
| `countries` | String array | `[]` | Filter by buyer country using ISO alpha-2 codes such as `DE`, `FR`, `ES` and `GB`. An empty list searches all countries. |
| `notice_types` | String | `both` | `both` includes tenders and award results, `tender` includes open tenders, and `award` includes award results. |
| `published_days_back` | Integer | `7` | Publication lookback from 1 to 60 UTC calendar days, including the current UTC day. |
| `active_only` | Boolean | `false` | Excludes known closed or expired tenders. Award results and tenders with an unreported deadline can still appear. |
| `deduplicate` | Boolean | `true` | Skips notice IDs delivered in the prior 90-day window for this run's Apify account. |
| `max_results` | Integer | `50` | Maximum matching dataset rows, from 1 to 1,000, subject to the run's charge limit. |

Example input for UK and EU solar and storage opportunities.

```json
{
  "category": "solar_bess",
  "keywords": ["grid-scale battery"],
  "countries": ["DE", "FR", "ES", "GB"],
  "notice_types": "tender",
  "published_days_back": 14,
  "active_only": true,
  "deduplicate": true,
  "max_results": 50
}
```

## Output

Each dataset item represents one published notice. The following real TED tender illustrates the field layout.

```json
{
  "notice_id": "TED-850684-2026",
  "source": "TED",
  "notice_type": "TENDER",
  "category_tag": "solar_bess",
  "title": "Poland – Solar photovoltaic modules – Energia dla środowiska - klaster energii na terenie Gminy Będzino",
  "buyer_name": "Gmina Będzino",
  "country": "PL",
  "published_date": "2026-12-08",
  "deadline_date": "2027-01-11",
  "estimated_value": null,
  "currency": null,
  "cpv_codes": ["09331200", "09332000", "31430000", "71314200"],
  "winning_suppliers": [],
  "official_url": "https://ted.europa.eu/en/notice/-/detail/850684-2026"
}
```

Award rows use `notice_type: "AWARD"` and list unique published winners. The amount is the procurement estimate where available. Otherwise an award may use a reported total or a single contract or award amount. Original currencies are retained. Missing scalar values are JSON `null` and missing lists are empty arrays. Submission deadlines retain the source calendar date. When multiple TED lot deadlines are available, the latest deadline determines eligibility. Multi-lot and general electrical-works results can cover broader projects. Review the official notice for lot-level scope, opening status, value basis and amendments.

### Pay per event and duplicate handling

With per-event pricing enabled, one `matched-notice` event follows each successfully stored new result. A repeated notice ID within a run, or within the default 90-day history, produces zero duplicate events. Unmatched rows and empty searches produce zero events. With `deduplicate: false`, notices can be delivered and charged again on a later run. Source prefixes keep the two identifier namespaces separate. Related publications with different IDs, such as a tender and subsequent award or new published amendment, are distinct notices.

The Actor stores `processed_notices.json` in a named Key-Value Store. Cloud runs for the same user serialize deduplication writes with a leased Apify request queue lock. Dataset writes, history writes and charges are separate platform operations. If a run loses its connection after Apify accepts a dataset write and before history is saved, retrying can deliver the row again. A charge failure after a recorded delivery is logged and is never deliberately retried.

## API and MCP

Run the published Actor by its Store ID, `<owner>/energy-electrical-tender-intelligence`, with the input fields above. In Apify Console, use the **Overview** view to open the original notices. Retrieve the full dataset through the run's `defaultDatasetId`.

```bash
curl --fail-with-body -X POST \
  -H "Authorization: Bearer $APIFY_TOKEN" \
  -H "Content-Type: application/json" \
  --data '{"category":"solar_bess","notice_types":"award","max_results":10}' \
  "https://api.apify.com/v2/actors/<owner>~energy-electrical-tender-intelligence/run-sync-get-dataset-items"
```

In an MCP client connected to Apify, resolve the Actor by Store ID and call it with the same JSON. Example request for an agent: “Use `<owner>/energy-electrical-tender-intelligence` to find electrical equipment awards in DE and GB from the last 14 days. Return the buyer, supplier, currency, value and official link.” The dataset schema describes the row fields to MCP clients. [Apify MCP documentation](https://docs.apify.com/platform/integrations/mcp)

## Official sources and reuse

- **TED** data comes from the Publications Office of the European Union. Its legal notice permits commercial and non-commercial reuse of published procurement notices unless otherwise indicated. This Actor normalizes the published data and links to the original publications. Source: European Union, TED. [TED Search API](https://docs.ted.europa.eu/ODS/latest/reuse/search-api.html) · [TED reuse terms](https://ted.europa.eu/en/legal-notice)
- **Find a Tender** is the UK Cabinet Office's official OCDS feed. Contains public sector information licensed under the Open Government Licence v3.0. [Find a Tender OCDS documentation](https://www.gov.uk/government/publications/open-contracting) · [Open Government Licence v3.0](https://www.nationalarchives.gov.uk/doc/open-government-licence/version/3/)

Both feeds are public and require no source API key. Find a Tender v1.0 returned an empty release package when requested with `stages=tender,award` during live verification. The Actor uses the unfiltered cursor feed and selects the requested stages from release tags, which also preserves combined tags and notices under the current UK regime. See the [live verification sample](sample_verification.md) for results from both portals.

## Run locally and publish

```bash
python -m venv .venv
# Activate the virtual environment before installing.
python -m pip install -r requirements.txt
python -m pytest -q
python -m src
```

For custom local input, put the JSON in `storage/key_value_stores/default/INPUT.json`. Local development and testing can use the Apify CLI with `apify run`. To publish the first reviewed build, authenticate the CLI, run `apify push --build-tag latest`, and complete the Store listing in Apify Console. Under Pay per event, configure `matched-notice` as the only paid event and set the price. Leave pricing for Actor start and `apify-default-dataset-item` at zero to avoid an additional charge. [Apify pay-per-event configuration](https://docs.apify.com/platform/actors/monetize/pay-per-event)

## Automated operations

Connect the Actor to this repository so Apify builds from `main` when new revisions are deployed. Use a non-production build tag such as `candidate` for those builds to keep the Store's `latest` on the reviewed release. The workflow picks the newest successful build already available in Apify, updates only the `beta` tag, then starts a 14-day canary with `max_results: 5` and `deduplicate: false`. It verifies the selected build ID, terminal run status, row count, dataset schema and unique IDs, then reports the result via Telegram. A source outage can fail the canary. A workflow triggered by a push can test an earlier build when the new one is still building.

Configure GitHub Actions secrets `APIFY_TOKEN`, `APIFY_ACTOR_ID`, `TELEGRAM_BOT_TOKEN`, `TELEGRAM_CHAT_ID` and `GEMINI_API_KEY`. The optional repository variable `GEMINI_MODEL` overrides `gemini-2.5-flash`. On a repairable failure, the workflow sends redacted run-log excerpts and relevant source code to Gemini. A proposal is limited to existing Actor source files. A separate job runs pytest without service secrets, and a final job automatically commits and pushes the verified proposal to `autofix/<run-id>-<attempt>`. Repairs are available for review and merge into `main`. Telegram reports success, a failed repair, failed tests or a diagnosis without a source patch.

For an external trigger, configure cron-job.org to send an HTTPS `POST` to GitHub's [workflow dispatch endpoint](https://docs.github.com/en/rest/actions/workflows#create-a-workflow-dispatch-event) for `autonomous_ops.yml`. Use a GitHub token with Actions write access and JSON body `{"ref":"main"}`. The workflow also triggers on pushes to `main` and serializes concurrent dispatches.
