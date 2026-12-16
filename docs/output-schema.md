# Actor output schema

Read the run's default dataset from the `results` output URL or with its `defaultDatasetId`. The [dataset schema](../.actor/dataset_schema.json) allows some nulls for compatibility that the current code does not emit.

| Field | Runtime JSON type | Meaning |
| --- | --- | --- |
| `notice_id` | string | `TED-<publication number>`, `FTS-<notice number>` or `FTS-<OCID>:<release ID>` for non-numbered FTS releases. |
| `source` | string | `TED` or `FTS`. |
| `notice_type` | string | `TENDER` or `AWARD`. |
| `category_tag` | string | `solar_bess`, `electrical_equipment` or `custom`. |
| `title` | string | Published notice, procedure or lot title for TED, and tender, award or contract title for FTS. TED's multilingual field parser prefers English when available. |
| `buyer_name` | string or null | Published buyer name, if usable. |
| `country` | string or null | Normalized two-letter TED buyer country, or `GB` for FTS. Null when the TED buyer country is unknown. |
| `published_date` | string | Source calendar date `YYYY-MM-DD`, taken from the beginning of the publication date string. |
| `deadline_date` | string or null | Calendar date of the selected submission or expression-of-interest deadline as represented at the parsed offset. Awards and tenders without a usable deadline have null. |
| `estimated_value` | number or null | Legacy alias of `estimated_value_amount`. |
| `currency` | string or null | Legacy alias of `estimated_value_currency`. |
| `cpv_codes` | array of strings | Unique, sorted eight-digit CPV codes. Empty if none are usable. |
| `winning_suppliers` | array of strings | Published winner names for awards, deduplicated case-insensitively. Empty for tenders or when no winner is available. |
| `official_url` | string | Source notice URL, or FTS procurement URL for a non-numbered release. |
| `capacity_spec` | string | Distinct ratings found in text, joined by `; `, such as `50 MW; 100 MWh`. Empty string if no rating matches. |
| `days_remaining` | integer or null | Legacy alias of `days_until_deadline`. |
| `sub_category` | string | Primary technical class from the title, related text or CPV. See [input values](input-schema.md). |
| `days_until_deadline` | integer or null | Parsed deadline's UTC date minus the run's UTC date. Can be negative. Null without a parsed deadline. |
| `procurement_category` | string | Keyword classification `grid_equipment`, `epc_construction`, `om_services` or `other`. |
| `urgency_level` | string | `unknown` if no deadline, `closed` below 0 days, `closing_soon` from 0 through 7 days, and `open` above 7 days. Certain FTS tender statuses force `closed` even when a deadline is missing or future. |
| `estimated_value_amount` | number or null | Finite, non-negative reported amount in source currency. Null if unavailable or invalid. |
| `estimated_value_currency` | string or null | A single published three-letter currency code, uppercased. Null if absent, ambiguous or invalid, even when there is a numeric amount. |
| `estimated_value_raw` | string or null | First available source string from the amount field used by the relevant parsing branch. It can preserve decimal formatting, with whitespace normalized. JSON numbers are not automatically stringified, so this field can be null with a valid numeric amount. |
| `cross_run_dedup_applied` | boolean | Whether named delivery history was usable for that emitted row. It does not report whether a charge was confirmed. |

## Deadlines and time zones

The Actor retains an offset provided by the source and assumes UTC for a timestamp without one. TED takes the latest parsed lot submission deadline and falls back to request-to-participate deadlines if no submission deadline is usable. It uses 23:59:59 with the date's supplied offset, if any, when the time is missing or cannot be paired, and end-of-day UTC if the timestamp fails to parse. FTS uses the tender period end date first, then the expression-of-interest end date if the first field is absent. It parses a date-only FTS value as midnight UTC. Output contains a date only. Active filtering checks the parsed instant, which can differ from the calendar-day urgency label on deadline day. Verify the exact time and zone with the issuing portal.

## Amount selection

TED first tries the procurement estimate, then the result value for an award, then the total value. FTS first tries `tender.value.amount` and uses `amountGross` if `amount` is absent. For awards with no usable tender value, it tries a single contract and then a single award with status other than cancelled or unsuccessful. Values are not summed across lots or converted between currencies. `estimated_value_raw` is supplemental source text. Use `estimated_value_amount` and `estimated_value_currency` for numeric analysis.
