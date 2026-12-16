# Actor input schema

All fields in the [input schema](../.actor/input_schema.json) are optional. Use `{}` for both sources, tenders and awards from the past seven UTC calendar days, and at most 50 results.

| Field | JSON type | Default | Behavior and limits |
| --- | --- | --- | --- |
| `category` | string | `"all"` | `all`, `solar_bess` or `electrical_equipment`. Selects built-in phrase and CPV rules for the vertical. |
| `keywords` | array of strings | `[]` | Adds phrase matches to the built-in criteria. A keyword-only match receives `category_tag: "custom"`. Blank entries are removed and surrounding whitespace is trimmed. |
| `countries` | array of strings | `[]` | Filters the buyer country field, not project location. Use two-letter ISO 3166-1 codes such as `DE`, `FR` or `GB`. Codes are normalized to uppercase and `UK` maps to `GB`. The Actor also accepts `XK`. Empty queries both portals for all available countries. The UK feed is skipped when the list excludes `GB`. |
| `sub_categories` | array of strings | `[]` | Case-sensitive exact values `Solar PV`, `BESS`, `Substation & Transformer`, `HV Cables & Grid`, `EV Charging` or `Other Energy`. Empty imposes no additional filter. |
| `notice_types` | string | `"both"` | `both`, `tender` or `award`. `tender` always excludes known closed or expired tenders, even with `active_only: false`. |
| `published_days_back` | integer | `7` | From 1 through 60 UTC calendar days, inclusive of today. A value of 1 means today only. The Actor filters the normalized source publication date. |
| `active_only` | boolean | `false` | Excludes tenders flagged closed or whose parsed deadline instant has passed. Tenders missing a deadline can still appear. Awards are unaffected. |
| `deduplicate` | boolean | `true` | Legacy persistent history switch. `false` disables the cross-run delivery history and billing ledger. |
| `deduplicate_across_runs` | boolean | `true` | Enables persistent history only with `deduplicate: true`, a non-empty store name and usable storage. Within-run deduplication by `notice_id` always applies. |
| `dedupStoreName` | string | `""` | Name of the key-value store for delivery and billing history. Surrounding whitespace is trimmed. Cloud runs also use an associated named request queue for a lease. Reuse the same name in the same account. |
| `max_results` | integer | `50` | From 1 through 1,000 emitted rows. The search can stop earlier when the SDK's remaining-charge check blocks another result. |

The Actor classifies notices using text and CPV matches, then filters the inferred primary sub-category. The run has no separate portal selector. TED is queried for every run, and Find a Tender is queried when the buyer-country filter is empty or includes GB. See [source coverage](data-sources.md) and [persistent history behavior](pricing.md).
