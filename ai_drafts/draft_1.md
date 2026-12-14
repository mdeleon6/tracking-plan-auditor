# 36.4% of add_to_cart events are missing `quantity` from Nov 1, 2020 to Jan 31, 2021

**Event:** add_to_cart
**Found by:** · **Date found:** 
**Severity:** Medium

## Description
The `quantity` field is missing from 36.4% of `add_to_cart` events between Nov 1, 2020 and Jan 31, 2021. This field records how many units of a product were added to the cart. Coverage over the whole period is 63.6%, while the required level is 99%, a gap of 35.4 percentage points.

`quantity` sits on the product (`items`) within each event. The tracking plan expects one product per event, the product actually added. An event counts as covered if at least one of its products has `quantity`.

The check results show two patterns:
- **A drop that may have lasted, starting Dec 9, 2020.** On Dec 9, 2020, Dec 10, 2020, Dec 11, 2020 and Dec 12, 2020, coverage was well below the previous 7 days combined. On each of these days, the next day with data was also still more than 10 points below the previous 7 days combined. The check results do not show whether coverage recovered after Dec 12, 2020.
- **Three single days with unusually low coverage:** Dec 25, 2020, Dec 29, 2020 and Jan 24, 2021. Coverage on these days was more than 10 points below the field's typical daily coverage of 53.3%.

The check results do not say why `quantity` is missing. It is not confirmed that these days share a cause.

## Evidence (Nov 1, 2020 to Jan 31, 2021)
- Overall: 36.4% of `add_to_cart` events are missing `quantity`, for a coverage of 63.6% against a 99% threshold. The total number of events is not in the check results.
- Typical daily coverage of `quantity`: 53.3%.
- **Days compared with the previous 7 days with data combined.** Each drop is more than 10 points and too large to be chance at that day's volume, using a binomial test corrected for the number of days checked.
  - Dec 9, 2020: 1018 of 1787 (57.0% coverage). The previous 7 days combined were 87.9%. The next day with data was 57.3%, still more than 10 points below.
  - Dec 10, 2020: 997 of 1739 (57.3% coverage). The previous 7 days combined were 81.8%. The next day with data was 50.7%, still more than 10 points below.
  - Dec 11, 2020: 1082 of 2135 (50.7% coverage). The previous 7 days combined were 76.6%. The next day with data was 56.3%, still more than 10 points below.
  - Dec 12, 2020: 777 of 1381 (56.3% coverage). The previous 7 days combined were 69.6%. The next day with data was 58.5%, still more than 10 points below.
  - Jan 24, 2021: 187 of 473 (39.5% coverage). The previous 7 days combined were 53.3%. The next day with data was 51.5%, back within 10 points.
- **Days compared with typical daily coverage of 53.3%.** Each drop is more than 10 points and too large to be chance, using a binomial test corrected for the number of days and fields checked. Together these days account for 883 missing records.
  - Dec 25, 2020: 199 of 462 (43.1% coverage)
  - Dec 29, 2020: 222 of 556 (39.9% coverage)
  - Jan 24, 2021: 187 of 473 (39.5% coverage)
- The check notes that a flagged day can mark where a lasting change starts. Once the lower level becomes normal, later days are no longer flagged.
- Possible, unconfirmed: the sequence from Dec 9, 2020 to Dec 12, 2020 may mark a lasting change in how `quantity` is sent. This fits two things in the check results:
  - The previous-7-days level falls on each flagged day, from 87.9% down to 69.6%.
  - The typical daily coverage of 53.3% is well below the earlier levels.
- Daily coverage for days other than those listed above is not in the check results.

## Impact
"Units added to cart" uses `quantity`, so that total cannot be trusted for this period.
- About a third of `add_to_cart` events have no unit count.
- Trends across the period may be misleading. If the lower coverage from Dec 9, 2020 onward is a lasting change, it could look like a fall in units added to cart when it is a change in tracking.
- The three low days (Dec 25, 2020, Dec 29, 2020 and Jan 24, 2021) may also show dips in units added to cart that reflect missing data rather than customer behavior. This is not confirmed.

This check only covers whether `quantity` is present. It does not show whether the number of `add_to_cart` events itself is complete.

**Why Medium:** units added to cart is a secondary total. The check results do not list any key business number, such as revenue, orders, units sold or conversion rates, as depending on `quantity` in `add_to_cart`. If any key number does depend on it, the severity should be raised to High.

## Suggested next steps
- **Dec 9, 2020 change:** Find out whether anything changed in how `add_to_cart` or its `items` are sent on or just before Dec 9, 2020. If something did change, record whether it was planned.
- **Recovery:** Pull daily `quantity` coverage for the rest of the period after Dec 12, 2020. The check results do not show this, so it is unknown whether coverage ever returned to its earlier level.
- **Single low days:** Look at Dec 25, 2020, Dec 29, 2020 and Jan 24, 2021 on their own. Check whether the events missing `quantity` on these days have anything in common. Do not assume they share a cause with the Dec 9, 2020 drop or with each other.
- **Downstream use:** Confirm with the owners of reporting that uses "units added to cart" whether any key business number depends on it. This decides whether the severity should change.
- **Plan check:** Confirm that the tracking plan's expectation of one product per event matches what is actually being sent.

## Acceptance criteria
- `quantity` coverage on `add_to_cart` events is at or above 99%, both overall and on each day.
- The cause of the drop starting Dec 9, 2020 is identified and confirmed. The ticket records whether it was planned or a bug.
- Daily coverage after Dec 12, 2020 is reviewed, and the last affected date is recorded.
- Any reporting of units added to cart between Nov 1, 2020 and Jan 31, 2021 carries a note about the missing `quantity` values until the data is fixed or the affected days are excluded.