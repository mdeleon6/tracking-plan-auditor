# `select_item` has no data from Nov 1, 2020 to Nov 22, 2020

**Event:** select_item
**Found by:** · **Date found:**
**Severity:** Medium

## Description
The automated missing-days check flags an event on any day in the data period when that event has no rows but other events did arrive. For `select_item`, the check results show 22 of 92 days with no data in the period Nov 1, 2020 to Jan 31, 2021. All of these days fall in one continuous stretch, from Nov 1, 2020 to Nov 22, 2020. `select_item` has data on every day from Nov 23, 2020 to Jan 31, 2021.

At least one other event arrived on every one of the days with no `select_item` data. Two related events, `add_to_cart` and `view_item_list`, also have no data on some of the same days. This overlap does not show that the gaps share a cause.

## Evidence (Nov 1, 2020 to Jan 31, 2021)
- Data period: Nov 1, 2020 to Jan 31, 2021 (92 days).
- Days with no `select_item` data: 22 of 92, from Nov 1, 2020 to Nov 22, 2020.
- Days with `select_item` data: Nov 23, 2020 to Jan 31, 2021.
- Total `select_item` events received on the 70 days with data: 31007.
- At least one other event was received on every day with no `select_item` data.
- These events have data on every day of the period: `add_payment_info`, `add_shipping_info`, `begin_checkout`, `click`, `first_visit`, `page_view`, `purchase`, `scroll`, `select_promotion`, `session_start`, `user_engagement`, `view_item`, `view_promotion`, `view_search_results`.
- `add_to_cart` also has no data on 16 of the days when `select_item` has no data: Nov 2, 2020 to Nov 15, 2020, and Nov 21, 2020 to Nov 22, 2020. Across the whole period, `add_to_cart` has no data on 18 days when other events arrived. The check results do not list the dates of the other `add_to_cart` gaps.
- `view_item_list` also has no data on 6 of the days when `select_item` has no data: Nov 12, 2020 to Nov 14, 2020, Nov 16, 2020 to Nov 17, 2020, and Nov 19, 2020. Across the whole period, `view_item_list` has no data on 59 days when other events arrived. The check results do not list the dates of the other `view_item_list` gaps.

## Impact
According to the tracking plan, `select_item` is used in the product list click-through rate and in item selection reporting.

- **Item selection reporting:** No `select_item` rows were received from Nov 1, 2020 to Nov 22, 2020. Reports covering that stretch will show no item selections. The check results cannot tell us whether selections happened on those days and were not received, or whether no selections happened.
- **Product list click-through rate:** This rate cannot be calculated from `select_item` for Nov 1, 2020 to Nov 22, 2020. Trends or comparisons that include that stretch will be misleading. `view_item_list` also has gaps, including some days in that stretch and 59 days across the whole period. The check results do not say how the rate is calculated, so it is unclear whether those gaps also affect it.
- Data received from Nov 23, 2020 on does not show that `select_item` is complete for those days. This check only looks at days with no rows at all.

A possible explanation, not confirmed by the check results, is that `select_item` tracking was not yet in place before Nov 23, 2020. Another unconfirmed possibility is that events were sent but not received or stored.

**Why Medium:** The tracking plan sets this severity. The affected uses are a product-list breakdown and item selection reporting. According to the check results, no key business number depends on this event, such as revenue, orders, units sold or overall conversion. `purchase` and `begin_checkout` have data on every day of the period.

## Suggested next steps
- Confirm when `select_item` tracking was first released. Did it start on Nov 23, 2020 as planned, or was it expected to send data from Nov 1, 2020?
- If `select_item` should have been sent from Nov 1, 2020 to Nov 22, 2020, check whether the events were collected but not loaded, and whether they can be recovered.
- Ask the owner of the product list click-through rate how it is calculated. Find out whether the `view_item_list` gaps affect it, including the days outside Nov 1, 2020 to Nov 22, 2020.
- Find out whether the `add_to_cart` and `view_item_list` gaps have the same cause as the `select_item` gap, or separate causes. Consider separate tickets for those two events, since their gaps go beyond the dates in this ticket.

## Acceptance criteria
- The start date of `select_item` tracking is confirmed and written down. Reports using `select_item` state that start date.
- If tracking was expected before Nov 23, 2020, `select_item` data from Nov 1, 2020 to Nov 22, 2020 is recovered, or is formally marked as unrecoverable.
- Going forward, `select_item` has rows on every day when other events arrive, and the missing-days check no longer flags it.