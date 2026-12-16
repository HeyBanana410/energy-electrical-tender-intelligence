# Pay-per-event pricing

The only paid event listed in the public Actor configuration on December 17, 2026 is `matched-notice`. There is no paid Actor Start or default-dataset-item event in that configuration. **Zero emitted results means $0 in Actor event charges at the current configuration.** [Apify Store](https://apify.com/lingfong/energy-electrical-tender-intelligence) · [Apify pay-per-event pricing](https://docs.apify.com/actors/monetize/pay-per-event)

| Apify discount tier | USD per charged notice | USD per 1,000 |
| --- | ---: | ---: |
| Free | $0.015 | $15.00 |
| Bronze | $0.0135 | $13.50 |
| Silver | $0.012 | $12.00 |
| Gold | $0.0105 | $10.50 |

Ten charged notices on the Free tier cost $0.15 at the listed rate. Review the run's event totals and your account's current rate for actual usage.

## When a result can be charged

1. A notice matches the filters and passes the retained delivery-history check and within-run `notice_id` check. The SDK pre-check can stop the search when the remaining budget cannot support one event.
2. When a named store is usable, the Actor saves the delivery fingerprint in `processed_notices.json` before writing the dataset row. It tries to remove that fingerprint if the dataset write raises an error.
3. After the dataset write, the Actor attempts one `matched-notice` charge. With a usable ledger it first checks the ledger by `notice_id`, then saves a `charging` intent before attempting a charge. If storing the intent fails, the row stays in the dataset and the charge call is skipped.

## Interruption and duplicate handling

- Both `deduplicate` and `deduplicate_across_runs` must be true, `dedupStoreName` must be non-empty, and the named storage must be usable. In cloud runs the leased request queue `<dedupStoreName>-lock` protects history operations. A missing name or disabled history uses only in-run deduplication. Storage setup or read/write fallback can let notices recur and be charged again. A lost or timed-out lease can fail processing.
- Delivery history is retained for up to 90 UTC calendar days including the current day and capped at 50,000 fingerprints. Billing history in `charge_states.json` has a separate 50,000-entry cap and no 90-day expiry in the code. The ledger key is the notice ID. A changed deadline may be delivered again while a retained charged state suppresses another event.
- A successful SDK call is recorded as `charged`. The code does not inspect the charged count. An exception records `charge_unknown` when possible. The Actor skips retained `pending`, `charging`, `charge_unknown` and `charged` states, including legacy status-only charged records. Suppressing a retry can leave a delivered notice uncharged if the earlier attempt never reached billing.
- Dataset, delivery history and billing are separate operations. A process can stop after pre-saving a fingerprint or after delivering a row. A retained fingerprint can suppress a later delivery even if the earlier run did not complete. A fresh store, eviction or loss of the ledger can remove repeat-charge protection. Use the same named store under the same account and check the charges Apify actually recorded.
