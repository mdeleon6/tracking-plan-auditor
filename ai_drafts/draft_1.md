# 36.4% of `add_to_cart` events are missing `quantity` from Nov 1, 2020 to Jan 31, 2021

**Event:** add_to_cart
**Found by:** · **Date found:** · **Severity:** Medium

## Description
The `quantity` field on `add_to_cart` events had 63.6% coverage from Nov 1, 2020 to Jan 31, 2021. This means 36.4% of events are missing it. The required level is 99%, so coverage is 35.4 percentage points short. `quantity` sits in the `items` part of the event. The tracking plan expects it on one product per event: the product actually added. An event counts as covered if at least one of its products has `quantity`.

Coverage dropped sharply on each day from Dec 9, 2020 to Dec 12, 2020. Each of those days was more than 10 percentage points below the previous 7 days with data combined. The next day with data after each one also stayed low. This pattern can mark the start of a lasting change. Once a lower level becomes normal, the check stops flagging later days. The check results do not confirm whether coverage stayed low through Jan 31, 2021.

The typical daily coverage for `quantity` was 53.3%. On Dec 25, 2020, Dec 29, 2020 and Jan 24, 2021, coverage fell well below even that level.

## Evidence (Nov 1, 2020 to Jan 31, 2021)
- **Whole period:** `quantity` coverage was 63.6%, so 36.4% of events are missing it. The threshold is 99% and the gap is 35.4 percentage points.
- **Typical daily coverage:** 53.3%.

**Days that dropped compared with the previous 7 days with data combined** (statistical test, corrected for the number of days checked):
- **Dec 9, 2020:** `quantity` was on 1018 of 1787 events (57.0%).
  - Previous 7 days combined: 87.9%.
  - Next day with data: 57.3%, still more than 10 points below the previous 7 days combined.
- **Dec 10, 2020:** `quantity` was on 997 of 1739 events (57.3%).
  - Previous 7 days combined: 81.8%.
  - Next day with data: 50.7%, still more than 10 points below.
- **Dec 11, 2020:** `quantity` was on 1082 of 2135 events (50.7%).
  - Previous 7 days combined: 76.6%.
  - Next day with data: 56.3%, still more than 10 points below.
- **Dec 12, 2020:** `quantity` was on 777 of 1381 events (56.3%).
  - Previous 7 days combined: 69.6%.
  - Next day with data: 58.5%, still more than 10 points below. The check results do not give the date of this next day.
- **Jan 24, 2021:** `quantity` was on 187 of 473 events (39.5%).
  - Previous 7 days combined: 53.3%.
  - Next day with data: 51.5%, back within 10 points of the previous 7 days combined.

**Days that dropped compared with the typical daily coverage of 53.3%** (binomial test, corrected for the number of days and fields checked):
- **Dec 25, 2020:** `quantity` was on 199 of 462 events (43.1%).
- **Dec 29, 2020:** `quantity` was on 222 of 556 events (39.9%).
- **Jan 24, 2021:** `quantity` was on 187 of 473 events (39.5%).
- Across these days combined, 883 records are missing `quantity`.

**Not in the check results:**
- Total event count and number of events missing `quantity` for the whole period.
- Daily coverage for days that were not flagged, including the days after Dec 12, 2020.
- The exact dates in each "previous 7 days with data" window.

## Impact
`quantity` is used for units added to cart. Any total or trend of units added to cart from Nov 1, 2020 to Jan 31, 2021 is incomplete, because 36.4% of events cannot contribute a quantity. Trends that span Dec 9, 2020 are especially at risk. Coverage drops there and appears to stay lower afterwards, so a fall in units added to cart around that date may reflect missing `quantity` values. The check results do not show whether real add-to-cart behavior also changed.

The cause of the drop starting Dec 9, 2020 is not confirmed. A change to how `add_to_cart` is tracked around that date is one possible, unconfirmed explanation. The causes of the low days on Dec 25, 2020, Dec 29, 2020 and Jan 24, 2021 are also not confirmed. These days may or may not share a cause with the drop starting Dec 9, 2020.

**Severity reasoning:** Units added to cart is a secondary total. The check results do not show any key business number, such as revenue, orders, units sold or conversion rates, depending on `quantity` in `add_to_cart`. That is why this is Medium rather than High. If any key number is found to depend on this field, the severity should be raised.

## Suggested next steps
- Find out whether anything changed in `add_to_cart` tracking on or just before Dec 9, 2020, such as a release or a change to how `items` is filled in.
- Get daily `quantity` coverage for the whole period. This would show:
  - whether the lower level that started Dec 9, 2020 continued through Jan 31, 2021
  - what coverage was before Dec 9, 2020. Even the 87.9% for the previous 7 days with data before that date is below the 99% threshold.
- Look at events missing `quantity` on Dec 25, 2020, Dec 29, 2020 and Jan 24, 2021, and check whether they have anything in common.
- Confirm that `quantity` is placed on the added product, as the tracking plan expects, and not on another product in the event.
- Get the total number of `add_to_cart` events missing `quantity` for the period, so the size of the gap in units added to cart can be stated.

## Acceptance criteria
- At least 99% of `add_to_cart` events have `quantity` on the added product, on every day.
- The cause of the drop starting Dec 9, 2020 is identified and recorded.
- The low days on Dec 25, 2020, Dec 29, 2020 and Jan 24, 2021 are explained or fixed.
- Any reporting of units added to cart from Nov 1, 2020 to Jan 31, 2021 notes that `quantity` coverage was incomplete, until the data is fixed or backfilled.