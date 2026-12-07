# 7.9% of purchases are missing `transaction_id`, `value`, `purchase_revenue`, `tax` and `payment_type` from Nov 1, 2020 to Jan 31, 2021

**Event:** purchase
**Found by:** · **Date found:** · **Severity:** High

## Description
Five required fields on the `purchase` event each have 92.1% coverage between Nov 1, 2020 and Jan 31, 2021. The required level is 0.99. The five fields are `transaction_id`, `value`, `purchase_revenue`, `tax` and `payment_type`.

Each field is missing on 450 records. Every pair of these fields is missing together on 450 records, so the same 450 purchase records lack all five fields. These 450 records also lack `shipping_tier`.

Most of the missing records fall on two periods with sharp drops: Dec 30, 2020 and Jan 26–31, 2021. The check results do not say why the fields are missing.

## Evidence (Nov 1, 2020 – Jan 31, 2021)
- **Overall:** each of the five fields is missing on 7.9% of `purchase` events, which is 92.1% coverage.
  - This is 6.9 percentage points below the 0.99 required level.
  - The total number of purchase events in the period is not in the check results.
- **Where the fields are sent:**
  - `purchase_revenue` is sent in `ecommerce`.
  - `transaction_id`, `value`, `tax` and `payment_type` are sent in `event_params`.
  - All five are measured per event.
- **Records missing each field:**
  - `transaction_id`, `value`, `purchase_revenue`, `tax` and `payment_type`: 450 each.
  - `shipping_tier`: 1533.
- **Overlap between fields:**
  - Every pair of the five fields is missing together on 450 records.
  - Each of the five fields is also missing together with `shipping_tier` on 450 records.
  - `shipping_tier` is missing on 1533 records in total. Only some of these records are also missing the five fields, so these numbers alone do not show a shared cause.
- **Days with a sharp drop:** on these days, coverage was more than 10 percentage points below the typical daily coverage of 96.3%.
  - The drop was too large to be chance at each day's volume, based on a binomial test corrected for the number of days and fields checked.
  - **Dec 30, 2020:** coverage was 22 of 37 (59.5%).
  - **Jan 26–31, 2021:** coverage was 50 of 282 (17.7%).
  - These days account for 247 missing records.
  - The check results do not give a daily breakdown for the other missing records in the period.

## Impact
The 450 affected records have no `value`, `purchase_revenue` or `tax`. These fields feed:
- revenue
- average order value
- revenue before and after tax

The records also have no `transaction_id`, which is used for:
- order counts
- removing duplicate purchases
- matching orders to the order system

Without `transaction_id`, these records cannot be deduplicated or matched to the order system. This means revenue and order totals for the period cannot be trusted. The check results do not show whether these records are real purchases, duplicates, or something else.

Dec 30, 2020 and Jan 26–31, 2021 are the most affected. Totals for those days in particular should not be relied on.

Orders and revenue by payment type are also incomplete, because the same records lack `payment_type`.

**Why High:** the missing data directly affects key business numbers, namely revenue, order counts and average order value. It is not limited to a single breakdown.

## Suggested next steps
- **Compare with the order system:** for Dec 30, 2020 and Jan 26–31, 2021, compare order counts and revenue from the order system with the tracked purchases. This shows whether the 450 records match real orders.
- **Get missing counts:**
  - the total number of `purchase` events in the period
  - a daily count of the missing records outside Dec 30 and Jan 26–31
- **Check other fields on the 450 records:** find out which fields are still populated on these records, such as items or other event parameters. This may show where they come from.
- **Ask about changes:** ask the team responsible for purchase tracking whether anything changed in how the `purchase` event was sent around Dec 30, 2020 or Jan 26, 2021. Any such change is a possible, unconfirmed explanation until it is checked.
- **Track `shipping_tier` separately:** its gaps extend beyond these 450 records, so it should not be assumed to share a cause with them.

## Acceptance criteria
- `transaction_id`, `value`, `purchase_revenue`, `tax` and `payment_type` each have coverage of at least 0.99 on `purchase` events for the period.
- No day has coverage for these fields more than 10 percentage points below typical daily coverage.
- There is a documented decision on how the 450 affected records are handled in revenue and order reporting. The options are to exclude them, restore them, or flag them.