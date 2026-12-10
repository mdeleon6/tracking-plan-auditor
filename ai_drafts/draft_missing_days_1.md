# `add_to_cart` has no data on 18 of 92 days from Nov 1, 2020 to Jan 31, 2021

**Event:** add_to_cart
**Found by:** · **Date found:** · **Severity:** High

## Description
The `add_to_cart` event has no rows on 18 of the 92 days from Nov 1, 2020 to Jan 31, 2021. Other events were received on every one of those days. The days with no `add_to_cart` data fall in two date ranges, Nov 2–Nov 15, 2020 and Nov 21–Nov 24, 2020. From Nov 25, 2020 to the end of the period, `add_to_cart` has data every day.

The check results show only what was received. They do not show whether people added items to their carts on the missing days. The cause of the gaps is not known.

## Evidence (Nov 1, 2020 – Jan 31, 2021)
- **Days with no data:** `add_to_cart` has no data on 18 of 92 days.
- **Days with data:** the check results report 58543 `add_to_cart` events across the 74 days with data.
- **Dates with data:**
  - Nov 1, 2020
  - Nov 16, 2020 to Nov 20, 2020
  - Nov 25, 2020 to Jan 31, 2021
- **Dates with no data:**
  - Nov 2, 2020 to Nov 15, 2020
  - Nov 21, 2020 to Nov 24, 2020
- **Other events on the missing days:** at least one other event was received on every day that `add_to_cart` has no data.
- **Events with data on every day of the period:**
  - Funnel steps on either side of `add_to_cart`: `view_item`, `begin_checkout`, `add_shipping_info`, `add_payment_info` and `purchase`.
  - All other events with complete days: `click`, `first_visit`, `page_view`, `scroll`, `select_promotion`, `session_start`, `user_engagement`, `view_promotion` and `view_search_results`.
- **`select_item` gaps on the same days:** `select_item` also has no data on 16 of the 18 missing days: Nov 2, 2020 to Nov 15, 2020 and Nov 21, 2020 to Nov 22, 2020. Across the whole period, `select_item` has no data on 22 days when other events arrived.
- **`view_item_list` gaps on the same days:** `view_item_list` also has no data on 4 of the 18 missing days: Nov 12, 2020 to Nov 14, 2020 and Nov 24, 2020. Across the whole period, `view_item_list` has no data on 59 days when other events arrived.
- **Overlap is not a shared cause:** the overlap with `select_item` and `view_item_list` is only partial. It does not show that the gaps share a cause.
- **Not in the check results:**
  - Daily `add_to_cart` counts.
  - Counts of other events on the missing days.
  - Which specific days `select_item` and `view_item_list` are missing outside these 18 days.

## Impact
The tracking plan sets this issue's severity as High. According to the tracking plan, `add_to_cart` is used in the add-to-cart rate, the cart-to-purchase conversion rate and the checkout funnel.

These are key conversion numbers. Any of them calculated over a date range that includes the missing days cannot be trusted. On those days the funnel shows activity before and after the cart step (`view_item`, `begin_checkout`, `purchase` and others have data), but nothing at the cart step itself.

Trends across November 2020 will also be misleading. Cart activity would appear to stop and restart, and the check results do not show whether that matches what users actually did.

Rows received on the days with data do not prove those days are complete. The check results do not confirm that `add_to_cart` totals for the other 74 days are correct.

## Suggested next steps
- **Confirm whether events exist upstream.** Check whether `add_to_cart` events for Nov 2–Nov 15, 2020 and Nov 21–Nov 24, 2020 exist at the collection source and can be reloaded, or whether they were never sent.
- **Check for tracking changes.** Look for any change to `add_to_cart` tracking, the site, or data loading around these date ranges. Treat any match as a possible cause until confirmed.
- **Investigate the related gaps.** Look into the `select_item` and `view_item_list` gaps alongside this one, without assuming they have the same cause as the `add_to_cart` gap. Get the full list of their missing days, which is not in the check results.
- **Flag affected reports.** Until this is resolved, flag or exclude the missing dates in any report of add-to-cart rate, cart-to-purchase conversion rate or the checkout funnel.

## Acceptance criteria
- `add_to_cart` has rows on every day in Nov 1, 2020 – Jan 31, 2021 on which other events were received. If the data cannot be recovered, the missing dates are documented with a confirmed reason.
- Reports using the add-to-cart rate, cart-to-purchase conversion rate or checkout funnel either exclude the missing dates or clearly mark them as incomplete.
- The automated missing-days check returns no flagged days for `add_to_cart` in this period, or only the documented ones.