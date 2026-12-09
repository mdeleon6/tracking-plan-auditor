# Shop sample: a made-up warehouse with planted tracking bugs

A small online shop with **one table per event** (`purchase`, `add_to_cart`, `page_view`, ...), each field its own column. This is how tools like Segment and RudderStack store events, and it is a different layout from GA4's single nested table. The sample tests the auditor on that layout without BigQuery.

The data is clean except for the bugs listed below, so the audit should find these and nothing else. Anything it reports that is not on this list is a false alarm.

## Build it

```
python samples/make_shop_db.py
```

This writes `samples/shop.duckdb` (about 3 MB, not committed). The random seed is fixed, so every run builds the same database. Open it in DBeaver or any DuckDB client to look at the tables.

## What's in it

- **Dates:** Jan 1 to Mar 31, 2026 (90 days)
- **Traffic:** weekends 30% busier than weekdays, plus or minus 10% random noise per day, so the checks have to tell a bug from normal variation
- **Tables:** `session_start`, `page_view`, `view_item`, `add_to_cart`, `begin_checkout`, `add_payment_info`, `purchase`, `checkout_progress`, `debug_click`
- **Tracking plan:** [`shop_plan/`](shop_plan/), in the same format as the GA4 plan in `tracking_plan/`. Fields use the location `column`, since every field is a column of its event's table.

## Planted bugs

| # | Bug | How it was planted |
|---|---|---|
| 1 | `purchase` not recorded on Feb 10, 11 and 12 | rows deleted on those days |
| 2 | `add_to_cart` fell to 30% of normal on Mar 4 | 70% of that day's rows deleted |
| 3 | `purchase.transaction_id` empty on about 40% of purchases, Feb 23 to Mar 1 | field emptied on a random share of that week's rows |
| 4 | `purchase.shipping_tier` empty on about 10% of purchases all quarter | field emptied on a random share of all rows |
| 5 | `purchase.value` and `currency` missing together on about 5% of purchases | both emptied on the same rows |
| 6 | `add_payment_info` fired twice per click on Jan 20 and 21 | every row on those days copied |
| 7 | `checkout_progress` still firing although the plan marks it deprecated | table present, plan status `deprecated` |
| 8 | `debug_click` firing but not in the plan | table present, no plan row |
| 9 | `refund` in the plan but never received | plan row, no table |

## Expected findings (the answer key)

Some bugs show up in more than one check, as they would in a real audit. The knock-on findings are marked.

| Check | Expected finding | From bug |
|---|---|---|
| Events | `debug_click` not in the plan | 8 |
| Events | `checkout_progress` deprecated but still firing | 7 |
| Events | `refund` planned but never received | 9 |
| Missing days | `purchase` on Feb 10, 11 and 12 | 1 |
| Low days | `add_to_cart` on Mar 4 (45 events vs 161 to 174 on nearby Wednesdays) | 2 |
| Coverage drop | `transaction_id` on Feb 23 to Mar 1 | 3 |
| Coverage shift | `transaction_id` on Feb 23 to 26, where the drop starts. Feb 27 is a real drop but falls just short once the test is corrected for every event and field checked (the coverage drop check still flags it), and by Feb 28 the lower level fills the 7-day baseline (knock-on) | 3 |
| Field gaps | `transaction_id` 96.8% overall (knock-on) | 3 |
| Field gaps | `shipping_tier` 90.3% | 4 |
| Field gaps | `value` 95.2% and `currency` 95.2% (knock-on) | 5 |
| Co-missing | `value` and `currency` missing together on the same 179 purchases | 5 |
| Dependency breaks | `add_payment_info` above `begin_checkout` on Jan 20 (108 vs 80) and Jan 21 (114 vs 72) | 6 |
| Dependency breaks | `begin_checkout` above `add_to_cart` on Mar 4 (73 vs 45) (knock-on) | 2 |

The field-gap threshold is 99% coverage, so each field bug also lowers that field's coverage for the whole quarter below it.
