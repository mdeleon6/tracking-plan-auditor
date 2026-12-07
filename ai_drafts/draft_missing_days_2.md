# `select_item` has no data on 22 of 92 days, from Nov 1, 2020 to Nov 22, 2020

**Event:** select_item
**Found by:** · **Date found:** · **Severity:** Medium

## Description
The `select_item` event has no rows on 22 of the 92 days between Nov 1, 2020 and Jan 31, 2021. All 22 days fall in one continuous block, Nov 1, 2020 to Nov 22, 2020. Every other day in the period has at least one `select_item` row.

At least one other event was received on each of these 22 days. Two related events, `add_to_cart` and `view_item_list`, also have no data on some of the same days. The check results do not say whether these gaps share a cause.

The check results only show what was received. They do not show whether item selections happened on these days.

## Evidence (Nov 1, 2020 – Jan 31, 2021)
- `select_item` has no data on 22 of 92 days. The dates are Nov 1, 2020 to Nov 22, 2020.
- On the 70 days with data, 31007 `select_item` events were received. These rows do not show whether the data on those days is complete.
- At least one other event was received on every one of the 22 days.
- These events have data on every day of the period: add_payment_info, add_shipping_info, begin_checkout, click, first_visit, page_view, purchase, scroll, select_promotion, session_start, user_engagement, view_item, view_promotion, view_search_results.
- `add_to_cart` also has no data on 16 of the 22 days: Nov 2, 2020 to Nov 15, 2020, and Nov 21, 2020 to Nov 22, 2020. Across the whole period, `add_to_cart` has no data on 18 days.
- `view_item_list` also has no data on 6 of the 22 days: Nov 12, 2020 to Nov 14, 2020; Nov 16, 2020 to Nov 17, 2020; and Nov 19, 2020. Across the whole period, `view_item_list` has no data on 59 days.
- The check results do not include any queries or a daily count of `select_item` events.

## Impact
According to the tracking plan, `select_item` is used for product list click-through rate and item selection reporting. Neither can be measured from this event for Nov 1, 2020 to Nov 22, 2020. Trends or period totals that include these dates will look different from trends that start after the gap.

The check results do not say how product list click-through rate is calculated. If it also uses `view_item_list`, that event's own gaps (59 days with no data across the period) would affect the rate as well. This has not been confirmed.

The severity is Medium because the tracking plan sets it. This is also consistent with the impact described in the check results. The affected uses are a click-through rate for product lists and item selection reporting. The check results do not list any key business number, such as revenue, orders or overall conversion, that depends on `select_item`. `purchase` has data on every day of the period.

## Suggested next steps
- Find out whether `select_item` tracking was planned to start after Nov 22, 2020, or whether it should have been sending data from Nov 1, 2020. Record the answer in the tracking plan.
- If the event should have been sending, check whether the data for Nov 1–22, 2020 can be recovered or pulled again.
- Look at the `add_to_cart` and `view_item_list` gaps separately. Their missing days only partly match the `select_item` gap, so do not assume a shared cause.
- Confirm how product list click-through rate is calculated and which events it uses. This will show how far the gaps in `select_item` and `view_item_list` affect it.
- Get a daily count of `select_item` for the 70 days with data. A count would show whether any of those days look unusually low, which this check does not cover.

## Acceptance criteria
- `select_item` has rows on every day of the period. Alternatively, the gap from Nov 1, 2020 to Nov 22, 2020 has a documented, confirmed explanation.
- Until the gap is resolved or explained, product list click-through rate and item selection reporting either exclude Nov 1, 2020 to Nov 22, 2020 or clearly flag those dates as having no `select_item` data.