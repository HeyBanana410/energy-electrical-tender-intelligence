# Official procurement sources

Both feeds are public. The Actor reads published notices and converts qualifying records to a common schema.

| Portal | Geographic scope in this Actor | Included notice types |
| --- | --- | --- |
| [Tenders Electronic Daily (TED)](https://ted.europa.eu/) | Procurement published in the EU's official TED portal, mainly EU buyers, with other buyer countries when published in TED. Uses the source buyer country. | Tender types `cn-standard`, `cn-social`, `cn-desg`. Award types `can-standard`, `can-social`, `can-desg`. |
| [UK Find a Tender (FTS)](https://www.find-tender.service.gov.uk/) | UK government Find a Tender release feed. All resulting rows use `GB`. | `tender`, `tenderUpdate`, `tenderAmendment` as tenders. `award`, `awardUpdate`, `contract`, `contractUpdate` as awards. Cancellation tags `tenderCancellation` and `awardCancellation` suppress the release. Award/contract tags take precedence when both stages appear. |

## Feed queries and classification

- **TED Search API v3.** Queries publication dates and configured notice types, using CPV families and phrases in notice titles and descriptions. It asks for publication number and date, type, title and description, buyer details, CPV, deadline fields, estimated and result values, currency and winner names. [TED Search API](https://docs.ted.europa.eu/api/latest/search.html)
- **FTS OCDS release packages v1.0.** Reads the cursor feed using its UTC update window, then filters source publication dates and maps release tags locally. Uses buyer and party names, tender items and lots, deadlines, values, awards and contracts as exposed in the release. The Actor does not pass a stage filter on this endpoint. [GOV.UK open contracting data](https://www.gov.uk/government/publications/open-contracting)
- **Shared matching.** Built-in phrase matches take precedence over CPV-only classifications. Added phrases allow custom matches. A primary technical sub-category is inferred from the title, then other notice text and then CPV. The labels and ratings are extracted signals for review.

## Attribution and reuse

- TED is published by the Publications Office of the European Union. Credit the European Union, TED, and confirm any applicable exceptions or reuse conditions in the source. [TED legal notice](https://ted.europa.eu/en/legal-notice)
- Find a Tender is an official UK government service. Contains public sector information licensed under the Open Government Licence v3.0, except where otherwise stated. [Open Government Licence](https://www.nationalarchives.gov.uk/doc/open-government-licence/version/3/)

The [MIT License](../LICENSE) covers this repository's code. For redistributions, retain source links and identify any normalization or transformation.
