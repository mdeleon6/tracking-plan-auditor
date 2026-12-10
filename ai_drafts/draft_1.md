# 36.4% of `add_to_cart` events are missing `quantity` from Nov 1, 2020 to Jan 31, 2021

**Event:** add_to_cart
**Found by:** · **Date found:** · **Severity:** Medium

## Description
The `add_to_cart` event is expected to carry a `quantity` value for the product that was added. Across Nov 1, 2020 to Jan 31, 2021, only 63.6% of `add_to_cart` events had it, so 36.4% did not. The required level is 99%, which leaves a gap of 35.4 percentage points.

Coverage also changed during the period. In the 7 days with data before Dec 9, 2020, 87.9% of events had the field. That is already below the 99% requirement. From Dec 9, 2020, coverage dropped to between 50.7% and 58.5% on the days shown in the check results. Three other days, Dec 25, 2020, Dec 29, 2020 and Jan 24, 2021, fell further below the field's typical daily level.

The check results do not show why `quantity` is missing.

## Evidence (Nov 1, 2020 – Jan 31, 2021)
These figures come from the required field coverage check. A field is flagged when its coverage is below 99%.

**How coverage is counted**
- `quantity` is stored in `items` and measured per event.
- The tracking plan expects the field on one product per event: the product actually added. An event counts as covered if at least one of its products has `quantity`.

**Overall**
- 63.6% of events had `quantity`, so 36.4% were missing it.
- That is 35.4 percentage points below the 99% threshold.

**Possible lasting drop from Dec 9, 2020**
Each day below was flagged as more than 10 points below the previous 7 days with data combined. Each drop was also too large to be chance, based on a binomial test corrected for the number of days checked.

| Day | Events with `quantity` | Previous 7 days combined | Next day with data |
|---|---|---|---|
| Dec 9, 2020 | 1018 of 1787 (57.0%) | 87.9% | 57.3% |
| Dec 10, 2020 | 997 of 1739 (57.3%) | 81.8% | 50.7% |
| Dec 11, 2020 | 1082 of 2135 (50.7%) | 76.6% | 56.3% |
| Dec 12, 2020 | 777 of 1381 (56.3%) | 69.6% | 58.5% |

- On every one of these days, the next day with data was still more than 10 points below the previous 7 days combined.
- The check notes that a flagged day can mark where a lasting change starts. Once the lower level becomes normal, later days are no longer flagged. This pattern fits a lasting drop starting Dec 9, 2020. However, the check results do not include daily coverage after Dec 12, 2020, so this is not confirmed.

**Single-day drops below the typical daily level**
The typical daily coverage for `quantity` is 53.3%. Each day below was more than 10 points under that level. Each drop was also too large to be chance, based on a binomial test corrected for the number of days and fields checked. Together, these days account for 883 missing records.
- Dec 25, 2020: 199 of 462 (43.1%)
- Dec 29, 2020: 222 of 556 (39.9%)
- Jan 24, 2021: 187 of 473 (39.5%)
  - Jan 24 was also flagged against the previous 7 days combined, which were at 53.3%.
  - The next day with data was at 51.5%, which is back within 10 points of the previous 7 days combined.

**Not in the check results**
- Total `add_to_cart` events for the period, and the number of events missing `quantity`
- Daily coverage for days that were not flagged, including the days after Dec 12, 2020
- Whether coverage ever reached 99% at any point in the period

## Impact
The check results list one use for `quantity`: the units added to cart total. That total depends on the quantity of each product added. Because 36.4% of events have no `quantity`, any units-added-to-cart figure for this period cannot be treated as complete.

Comparisons over time will also be misleading. Coverage was at 87.9% in the 7 days with data before Dec 9, 2020, and between 50.7% and 58.5% on the flagged days after it. A fall in units added to cart around Dec 9 could therefore reflect the drop in `quantity` coverage rather than a change in shopping behaviour.

This check measures whether `quantity` is present. It does not show whether the number of `add_to_cart` events itself is complete.

**Why Medium:** Units added to cart is a secondary total. The check results do not list any key business number that depends on `quantity`, such as revenue, orders, units sold or conversion rates. If units added to cart turns out to feed one of those numbers, this ticket should be raised to High.

## Suggested next steps
- Find out whether anything changed in how `add_to_cart` is tracked on or around Dec 9, 2020, such as a release or a tagging change. There is no confirmed cause at this point.
- Pull daily `quantity` coverage for the whole period to answer three questions:
  - Did coverage stay at the lower level after Dec 12, 2020?
  - Was coverage ever at or above 99% before Dec 9, 2020?
  - Where did the shortfall come from in the period before Dec 9?
- Compare `add_to_cart` events with and without `quantity` to find what the affected events have in common. Look separately at the Dec 25, 2020, Dec 29, 2020 and Jan 24, 2021 drops.
- Confirm with the people who use units added to cart:
  - Which reports rely on it?
  - Does any key business number depend on it?
  - How are events without `quantity` currently treated in those reports? For example, are they skipped, or counted as one unit?

## Acceptance criteria
- At least 99% of `add_to_cart` events have `quantity` on the product that was added.
- When the coverage check is re-run, no day is flagged against either the field's typical daily coverage or the previous 7 days combined.
- Until the fix is confirmed, any report of units added to cart for Nov 1, 2020 to Jan 31, 2021 states that `quantity` coverage was 63.6% for that period.