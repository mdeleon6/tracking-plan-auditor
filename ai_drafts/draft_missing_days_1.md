# `add_to_cart` has no data on 18 of 92 days from Nov 1, 2020 to Jan 31, 2021

**Event:** add_to_cart
**Found by:** · **Date found:** · **Severity:** High

## Description
An automated missing-days check flagged the `add_to_cart` event. It found no rows for this event on 18 of the 92 days from Nov 1, 2020 to Jan 31, 2021, even though other events arrived on each of those days. The gaps fall in two stretches, Nov 2, 2020 to Nov 15, 2020 and Nov 21, 2020 to Nov 24, 2020.

Two other events, `select_item` and `view_item_list`, also have no data on some of the same days. The check results do not show whether these gaps are related. Gaps on the same days do not prove a shared cause.

The check results only show what was received. They do not show whether people stopped adding items to their carts on these days or whether the activity happened and was not recorded.

## Evidence (Nov 1, 2020 to Jan 31, 2021)
- The data period is Nov 1, 2020 to Jan 31, 2021 (92 days).
- `add_to_cart` has no data on 18 of 92 days. At least one other event was received on every one of these days.
- Dates with `add_to_cart` data:
  - Nov 1, 2020
  - Nov 16, 2020 to Nov 20, 2020
  - Nov 25, 2020 to Jan 31, 2021
- Dates with no `add_to_cart` data:
  - Nov 2, 2020 to Nov 15, 2020
  - Nov 21, 2020 to Nov 24, 2020
- Total `add_to_cart` events received on the 74 days with data: 58543. The check results do not show whether this count is complete for those days.
- These events have data on every day of the period: `add_payment_info`, `add_shipping_info`, `begin_checkout`, `click`, `first_visit`, `page_view`, `purchase`, `scroll`, `select_promotion`, `session_start`, `user_engagement`, `view_item`, `view_promotion`, `view_search_results`.
- `select_item` also has no data on 16 of the 18 days: Nov 2, 2020 to Nov 15, 2020 and Nov 21, 2020 to Nov 22, 2020. Across the whole period, `select_item` has no data on 22 days when other events arrived. The check results do not list its other missing days.
- `view_item_list` also has no data on 4 of the 18 days: Nov 12, 2020 to Nov 14, 2020 and Nov 24, 2020. Across the whole period, `view_item_list` has no data on 59 days when other events arrived. The check results do not list its other missing days.

## Impact
The tracking plan sets the severity to High, and the effect on key numbers supports that rating. According to the tracking plan, `add_to_cart` is used in the add-to-cart rate, the cart-to-purchase conversion rate and the checkout funnel. These are key conversion rates.

On the 18 days with no `add_to_cart` data, `purchase`, `begin_checkout`, `view_item` and `session_start` all have data. Any rate or funnel step that uses `add_to_cart` will therefore show no cart activity on those days while the steps around it show activity. Add-to-cart rates, cart-to-purchase conversion rates and funnel drop-off for any period that includes these days cannot be trusted until it is known whether cart activity happened on them. This includes period totals and comparisons across November.

The check results do not show whether the 58543 events received on the other 74 days are complete. Reports that use only those days should not be assumed to be correct either.

## Suggested next steps
- Find out whether `add_to_cart` was being sent on Nov 2, 2020 to Nov 15, 2020 and Nov 21, 2020 to Nov 24, 2020. For example, check for tracking changes, releases or outages on or around those dates. No cause is confirmed in the check results.
- If another source records cart activity, check whether it shows carts on these dates. That would show whether the activity happened but was not received.
- Look into the `select_item` and `view_item_list` gaps separately, and find out whether anything links them to the `add_to_cart` gaps. Get the full list of missing days for both events, because the check results give only the counts outside the 18 days.
- Until this is resolved, flag or exclude the 18 days in any report that uses the add-to-cart rate, the cart-to-purchase conversion rate or the checkout funnel.
- If the data can be recovered or re-sent for these dates, re-run the missing-days check afterwards.

## Acceptance criteria
- `add_to_cart` has rows on every day from Nov 1, 2020 to Jan 31, 2021. Or, for any day that still has none, it is confirmed and documented that no cart activity happened that day.
- Reports using the add-to-cart rate, the cart-to-purchase conversion rate or the checkout funnel clearly mark or exclude any dates where `add_to_cart` data is missing.
- The missing-days check no longer flags `add_to_cart` for the data period. Any remaining flagged days are documented with a confirmed reason.