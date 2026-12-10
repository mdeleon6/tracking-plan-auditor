# `select_item` has no data on 22 of 92 days, Nov 1, 2020 to Nov 22, 2020

**Event:** select_item
**Found by:**
**Date found:**
**Severity:** Medium

## Description
The automated missing-days check flagged `select_item` for 22 of the 92 days in the data period (Nov 1, 2020 to Jan 31, 2021). The check flags a day when an event has no rows but other events still arrived. All 22 flagged days fall in one block, Nov 1, 2020 to Nov 22, 2020. `select_item` has data on every day from Nov 23, 2020 to Jan 31, 2021.

The check results only show what was received. They do not show whether item selections happened on Nov 1 to Nov 22, 2020, or whether they happened and were not recorded. The days with data, Nov 23, 2020 onward, are also not proven to be complete.

Two related events also have no data on some of the same days: `add_to_cart` and `view_item_list`. The check results do not show that these gaps share a cause with the `select_item` gap.

## Evidence (Nov 1, 2020 – Jan 31, 2021)
- `select_item` has no data on 22 of 92 days.
- **Dates with no data:** Nov 1, 2020 to Nov 22, 2020.
- **Dates with data:** Nov 23, 2020 to Jan 31, 2021.
- **Total `select_item` events received:** 31007, across the 70 days with data.
- **Other events on the gap days:** At least one other event was received on every day `select_item` has no data.
- **Events with data on every day of the period:** add_payment_info, add_shipping_info, begin_checkout, click, first_visit, page_view, purchase, scroll, select_promotion, session_start, user_engagement, view_item, view_promotion and view_search_results.
- **`add_to_cart`:**
  - It has no data on 16 of the `select_item` gap days: Nov 2, 2020 to Nov 15, 2020, and Nov 21, 2020 to Nov 22, 2020.
  - Across the whole period, it has no data on 18 days when other events arrived.
  - The check results do not list its other missing dates.
- **`view_item_list`:**
  - It has no data on 6 of the `select_item` gap days: Nov 12, 2020 to Nov 14, 2020, Nov 16, 2020 to Nov 17, 2020, and Nov 19, 2020.
  - Across the whole period, it has no data on 59 days when other events arrived.
  - The check results do not list its other missing dates.

## Impact
The tracking plan says `select_item` is used for product list click-through rate and item selection reporting.

- **Item selection reporting:** Any report covering Nov 1 to Nov 22, 2020 will show no item selections. Trends across the full period will appear to start on Nov 23, 2020, and that may not reflect real behavior.
- **Product list click-through rate:** This rate cannot be trusted for Nov 1 to Nov 22, 2020. The check results do not say how the rate is calculated. If it also uses `view_item_list`, that event has its own gaps (59 days across the period), which could affect the rate on other dates as well.

**Severity:** The tracking plan sets the severity to Medium, and this ticket keeps it. The affected uses are a secondary rate and one type of reporting. The check results do not show that a key business number, such as revenue, orders or overall conversion, depends on `select_item`. `purchase` has data on every day of the period.

**Possible cause (unconfirmed):** `select_item` tracking may not have been in place before Nov 23, 2020. The check results do not confirm this or any other cause.

## Suggested next steps
- **Confirm when tracking started.** Find out when `select_item` tracking was added or turned on. Was data expected for Nov 1 to Nov 22, 2020?
- **Check the source.** If data was expected for those days, check whether `select_item` events for Nov 1 to Nov 22, 2020 exist upstream and were dropped before reaching this dataset.
- **Get the full gap lists for related events.**
  - `add_to_cart`: get all 18 missing dates. The check results list only the 16 that overlap with `select_item`.
  - `view_item_list`: get all 59 missing dates. The check results list only the 6 that overlap with `select_item`.
  - Each of these may need its own ticket.
- **Confirm the click-through rate calculation.** Find out which events product list click-through rate is based on. This shows whether the `view_item_list` gaps also affect it.

## Acceptance criteria
- One of the following is true:
  - Re-running the missing-days check shows `select_item` has data on every day of the period on which other events arrive.
  - Nov 1 to Nov 22, 2020 is confirmed and documented as a period when `select_item` was not tracked.
- Product list click-through rate and item selection reporting either exclude Nov 1 to Nov 22, 2020 or clearly mark those dates as having no `select_item` data.