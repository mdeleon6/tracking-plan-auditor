# 36.4% of `add_to_cart` events are missing `quantity` from Nov 1, 2020 to Jan 31, 2021

**Event:** add_to_cart
**Found by:** · **Date found:** · **Severity:** Medium

## Description
The `add_to_cart` event is expected to send a `quantity` field on the product being added to the cart. From Nov 1, 2020 to Jan 31, 2021, 36.4% of `add_to_cart` events arrived without it.

The check counts an event as covered if at least one of its products has `quantity`. That is because the tracking plan expects the field on one product per event: the product actually added. Overall coverage was 63.6%. The required level is 0.99, so coverage is 35.4 percentage points short.

Coverage dropped sharply on Dec 9, 2020 and was still lower on each of the next days checked. The check results do not show whether it ever recovered. A second, separate low day was flagged on Jan 24, 2021.

The check results do not say why `quantity` is missing.

## Evidence (Nov 1, 2020 – Jan 31, 2021)
- **Whole period:** coverage of `quantity` was 63.6%, so 36.4% of events were missing it. The threshold is 0.99, and the gap to threshold is 35.4 percentage points.
- **Missing totals:** the check results do not give the total number of `add_to_cart` events or the number missing `quantity` for the whole period.
- **How days were flagged:** a day was flagged when its coverage was more than 10 percentage points below the previous 7 days with data combined, and the drop was too large to be chance at that day's volume. The test was a binomial test, corrected for the number of days checked.
- **What a flagged day can mean:** the check notes that a flagged day can mark where a lasting change starts. Once the lower level becomes normal, later days are no longer flagged.
- **Before Dec 9, 2020:** the previous 7 days combined had 87.9% coverage. This is already below the 0.99 threshold.
- **Daily coverage is not available:** the check results do not include daily coverage for Nov 1 – Dec 8, 2020, so it is unknown when coverage first fell below 0.99.
- **Flagged days, Dec 9 – Dec 12, 2020:**

| Day | Events with `quantity` | Coverage | Previous 7 days combined | Next day with data |
|---|---|---|---|---|
| Dec 9, 2020 | 1018 of 1787 | 57.0% | 87.9% | 57.3% |
| Dec 10, 2020 | 997 of 1739 | 57.3% | 81.8% | 50.7% |
| Dec 11, 2020 | 1082 of 2135 | 50.7% | 76.6% | 56.3% |
| Dec 12, 2020 | 777 of 1381 | 56.3% | 69.6% | 58.5% |

- **Dec 9 – Dec 12 did not recover:** on each of these days, the next day with data was still more than 10 points below the previous 7 days combined.
- **After Dec 12:** no later December days were flagged. The check results do not show whether coverage recovered or whether the lower level simply became the new normal.
- **Jan 24, 2021:** 187 of 473 events had `quantity` (39.5%). The previous 7 days combined had 53.3%. The next day with data had 51.5%, which is back within 10 points of the previous 7 days combined.
- **Jan 24 compared with December:** the 53.3% for the 7 days before Jan 24 is still far below the 0.99 threshold. It is also below the 87.9% seen before Dec 9.
- **Holidays:** no holiday is named for any of these dates in the check results.

## Impact
According to the tracking plan, `quantity` is used for **units added to cart**. Any total of units added to cart for this period will be too low, because about a third of events have no quantity to count.

Trends will also be misleading. Because of the drop starting Dec 9, 2020, units added to cart may appear to fall from that date even if cart activity did not change. The check results only show which fields were received. They do not show whether the underlying activity changed.

**Why this is Medium:** units added to cart is a secondary total. The check results list no key business number, such as revenue, orders, units sold or conversion rates, that depends on `quantity` on `add_to_cart`. Counts of `add_to_cart` events themselves do not depend on this field.

This rating assumes units added to cart does not feed a key business number. If it does, the severity should be raised to High.

## Suggested next steps
- **Find what changed around Dec 9, 2020.** Check for releases or tracking changes to `add_to_cart` or its `items` data around that date. It is unconfirmed whether a change caused the drop.
- **Get daily coverage for the full period.** Pull daily `quantity` coverage for all of Nov 1, 2020 – Jan 31, 2021, with event counts. This would show:
  - when coverage first fell below 0.99
  - whether it recovered after Dec 12, 2020
  - the total number of affected events, which the check results do not give
- **Look at Jan 24, 2021 separately.** Check whether it has its own explanation. Coverage on the next day with data was back within 10 points of the previous 7 days, so it may not be connected to the December drop. This is unconfirmed.
- **Look for a pattern in the affected events.** Check whether events missing `quantity` share anything, such as platform, app version, page or product type.
- **Confirm how units added to cart is used.** Check whether it feeds any key business number, such as units sold, and adjust the severity if it does.

## Acceptance criteria
- At least 0.99 of `add_to_cart` events have `quantity` on the product added, every day.
- The daily coverage check flags no days for `quantity` on `add_to_cart`.
- Reports of units added to cart that cover Nov 1, 2020 – Jan 31, 2021 are labelled as incomplete, or exclude the affected days. The affected days should be confirmed once daily coverage for the full period is available.