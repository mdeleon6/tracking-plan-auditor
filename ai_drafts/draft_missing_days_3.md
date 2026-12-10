# `view_item_list` has no data on 59 of 92 days from Nov 1, 2020 to Jan 31, 2021

**Event:** view_item_list
**Found by:** · **Date found:** · **Severity:** High

## Description
The `view_item_list` event, which records views of product lists, has no rows on 59 of the 92 days in the data period. On each of those days, at least one other event was received. Across the 33 days that do have data, only 71 `view_item_list` events were received in total.

The check results show which days had data, but not why the other days are empty. Two other events, `add_to_cart` and `select_item`, also have no data on some of the same days. This overlap does not prove a shared cause.

## Evidence (Nov 1, 2020 – Jan 31, 2021)
- **How the problem was found:** An automated missing-days check flags an event for any day in the data period when that event has no rows but other events arrived.
- **Overall:** `view_item_list` has no data on 59 of 92 days. At least one other event was received on every one of these days.
- **Volume on days with data:** 71 events in total across 33 days. The check results do not give an expected volume, so it is not known whether 71 is lower than expected.
- **Events with data on every day of the period:** `add_payment_info`, `add_shipping_info`, `begin_checkout`, `click`, `first_visit`, `page_view`, `purchase`, `scroll`, `select_promotion`, `session_start`, `user_engagement`, `view_item`, `view_promotion`, `view_search_results`.
- **Dates with data for `view_item_list`:**
  - Nov 1, 2020 to Nov 11, 2020
  - Nov 15, 2020
  - Nov 18, 2020
  - Nov 20, 2020 to Nov 23, 2020
  - Nov 26, 2020 to Nov 28, 2020
  - Nov 30, 2020 to Dec 1, 2020
  - Dec 4, 2020
  - Dec 7, 2020
  - Dec 10, 2020 to Dec 12, 2020
  - Jan 3, 2021
  - Jan 9, 2021 to Jan 10, 2021
  - Jan 16, 2021
  - Jan 23, 2021
  - Jan 28, 2021
- **Dates with no data for `view_item_list`:**
  - Nov 12, 2020 to Nov 14, 2020
  - Nov 16, 2020 to Nov 17, 2020
  - Nov 19, 2020
  - Nov 24, 2020 to Nov 25, 2020
  - Nov 29, 2020
  - Dec 2, 2020 to Dec 3, 2020
  - Dec 5, 2020 to Dec 6, 2020
  - Dec 8, 2020 to Dec 9, 2020
  - Dec 13, 2020 to Jan 2, 2021
  - Jan 4, 2021 to Jan 8, 2021
  - Jan 11, 2021 to Jan 15, 2021
  - Jan 17, 2021 to Jan 22, 2021
  - Jan 24, 2021 to Jan 27, 2021
  - Jan 29, 2021 to Jan 31, 2021
- **Overlap with `add_to_cart`:** `add_to_cart` also has no data on 4 of the days above: Nov 12, 2020 to Nov 14, 2020, and Nov 24, 2020. Across the whole period, `add_to_cart` has no data on 18 days when other events arrived. The check results do not list all 18 dates.
- **Overlap with `select_item`:** `select_item` also has no data on 6 of the days above: Nov 12, 2020 to Nov 14, 2020, Nov 16, 2020 to Nov 17, 2020, and Nov 19, 2020. Across the whole period, `select_item` has no data on 22 days when other events arrived. The check results do not list all 22 dates.

## Impact
According to the tracking plan, `view_item_list` is used for product list views and for the list-to-product funnel step.

- **Product list views:** Any count or trend of product list views over this period cannot be trusted. On 59 days the event has no rows at all, so those days will show zero product list views.
- **List-to-product funnel step:** This step cannot be calculated on the days with no `view_item_list` data. The check results show that `view_item` has data on every day. Any funnel that starts from `view_item_list` will therefore be distorted across the period.
- **Days with data:** Having rows on the 33 days with data does not show that those days are complete. The check results do not say whether 71 events is a normal volume.
- **What the empty days mean:** The check results only show that no rows were received. They do not show whether product list views actually happened on those days.

The severity is High because the tracking plan sets it at High. Under this ticket's severity rules, the issue could arguably be rated Medium. The check results show that `purchase` and the checkout events arrived on every day, so the overall order count does not appear to depend on `view_item_list`. The affected numbers are a funnel step and a product list view report. However, the check results do not show whether any key conversion rate is built on the list-to-product step. The severity is kept as set by the plan, and a review is requested below.

## Suggested next steps
- **Confirm expected behavior:** Find out whether `view_item_list` is expected to fire every day. For example, check whether it is set up on all product list pages or only some.
- **Look for implementation changes:** Check whether any tracking or site changes line up with the days that have no data, especially the run from Dec 13, 2020 to Jan 2, 2021.
- **Check whether the data can be recovered:** Find out whether a re-pull or backfill could bring in rows for the missing days. If it does, re-run the missing-days check.
- **Investigate the related events:** Get the full list of the 18 `add_to_cart` days and 22 `select_item` days with no data. Investigate them separately, and treat any shared cause with `view_item_list` as possible but unconfirmed until it is checked.
- **Review the severity:** Ask the tracking plan owner to review the High rating, given that the purchase and checkout events arrived on every day.

## Acceptance criteria
- `view_item_list` has rows on every day in the data period on which other events arrive. Alternatively, every day without rows has a documented and confirmed explanation.
- The daily volume of `view_item_list` is confirmed to be in line with what is expected, compared with an agreed reference.
- Until the issue is fixed, any product list view report or list-to-product funnel covering this period flags or excludes the days with no `view_item_list` data.