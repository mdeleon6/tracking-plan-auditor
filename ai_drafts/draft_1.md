# 36.4% of `add_to_cart` events are missing `quantity` from Nov 1, 2020 to Jan 31, 2021

**Event:** add_to_cart
**Found by:** · **Date found:** · **Severity:** Medium

## Description
The `quantity` field is missing from 36.4% of `add_to_cart` events between Nov 1, 2020 and Jan 31, 2021. Coverage for the period is 63.6%. The required threshold is 0.99, so coverage falls short by 35.4 percentage points.

`quantity` is sent on the products (`items`) in each event. The tracking plan expects it on one product per event, the product actually added. An event counts as covered if at least one of its products has `quantity`.

Coverage dropped sharply on Dec 9, 2020 and kept falling through Dec 12, 2020. The check results suggest the lower level may have continued after that, but they do not give daily coverage after Dec 13, 2020. Three other days (Dec 25, 2020, Dec 29, 2020 and Jan 24, 2021) had coverage well below the field's typical daily coverage. Coverage was already below the threshold before the drop: the 7 days before Dec 9, 2020 had 87.9% coverage combined.

## Evidence (Nov 1, 2020 – Jan 31, 2021)
- **Whole period:** 63.6% of `add_to_cart` events have `quantity` and 36.4% are missing it. The threshold is 0.99, with a gap of 35.4 percentage points. The check results do not give the total number of events for the period.

- **Days far below typical daily coverage:** The typical daily coverage for `quantity` is 53.3%. Each day below was more than 10 percentage points under that level, and the drop was too large to be chance at that day's volume. This was checked with a binomial test, corrected for the number of days and fields checked. Together, these three days have 883 records missing `quantity`.
  - Dec 25, 2020: 199 of 462 events had `quantity` (43.1%)
  - Dec 29, 2020: 222 of 556 events had `quantity` (39.9%)
  - Jan 24, 2021: 187 of 473 events had `quantity` (39.5%)

- **Days far below the previous 7 days:** Each day below was more than 10 percentage points under the previous 7 days with data combined, and the drop was too large to be chance at that day's volume. This was checked with a binomial test, corrected for the number of days checked.
  - Dec 9, 2020: 1018 of 1787 had `quantity` (57.0%). Previous 7 days combined: 87.9%. Next day with data: 57.3%, still more than 10 points below.
  - Dec 10, 2020: 997 of 1739 (57.3%). Previous 7 days combined: 81.8%. Next day with data: 50.7%, still more than 10 points below.
  - Dec 11, 2020: 1082 of 2135 (50.7%). Previous 7 days combined: 76.6%. Next day with data: 56.3%, still more than 10 points below.
  - Dec 12, 2020: 777 of 1381 (56.3%). Previous 7 days combined: 69.6%. Next day with data: 58.5%, still more than 10 points below.
  - Jan 24, 2021: 187 of 473 (39.5%). Previous 7 days combined: 53.3%. Next day with data: 51.5%, back within 10 points.

- **How to read these flags:** A flagged day can mark the start of a lasting change. Once the lower level becomes normal, later days are no longer flagged. The run of flags from Dec 9 to Dec 12, 2020 fits this pattern. The "previous 7 days" figure falls each day as more low days enter it.

- **Jan 24, 2021** was flagged by both checks. Coverage was back within 10 points of the previous 7 days on the next day with data.

- **Missing from the check results:**
  - Daily coverage for Nov 1 – Dec 8, 2020 and for Dec 13, 2020 – Jan 31, 2021.
  - How "typical daily coverage" is calculated. It is 53.3%, which differs from the whole-period coverage of 63.6%.
  - Whether events missing `quantity` still contain products.

## Impact
According to the tracking plan, `quantity` is used for **units added to cart**. Any count of units added to cart for this period will be incomplete. Any comparison of units added to cart before and after Dec 9, 2020 may be misleading, because coverage dropped from that date.

This ticket is **Medium** rather than High because units added to cart is a secondary total. The check results do not list any key business number, such as revenue, orders, units sold or conversion rates, that depends on `quantity` on `add_to_cart`. If any of those numbers use this field, the severity should be reviewed.

The check results do not show why coverage dropped. A change to `add_to_cart` tracking around Dec 9, 2020 is one possible explanation, but it is unconfirmed. The check results also do not show whether Dec 25, 2020, Dec 29, 2020 and Jan 24, 2021 share a cause with the December drop or with each other.

## Suggested next steps
- Confirm whether any change was made to how `add_to_cart` or its `items` are sent on or just before Dec 9, 2020.
- Pull daily `quantity` coverage for the full period:
  - to see the level before Dec 9, 2020, given that the 7 days before were 87.9% combined;
  - to see whether coverage recovered at any point after Dec 12, 2020.
- Look at events missing `quantity` on Dec 25, 2020, Dec 29, 2020 and Jan 24, 2021, and check whether they have anything in common.
- Check whether events missing `quantity` still have products in `items`, or have no products at all.
- Find out how current reports of units added to cart handle events with no `quantity`, for example whether they are skipped or counted some other way.
- Confirm with the tracking plan owner which reports use `quantity` on `add_to_cart`, and whether any key business number depends on it.

## Acceptance criteria
- `quantity` coverage on `add_to_cart` events is at or above the 0.99 threshold.
- The coverage checks flag no days for `quantity` on `add_to_cart`.
- Any report of units added to cart for Nov 1, 2020 to Jan 31, 2021 notes that `quantity` is incomplete, especially from Dec 9, 2020 on.