# `view_item_list` has no data on 59 of 92 days from Nov 1, 2020 to Jan 31, 2021

**Event:** view_item_list
**Found by:** · **Date found:**
**Severity:** High

## Description
The `view_item_list` event, which records when someone views a list of products, has no rows on 59 of the 92 days from Nov 1, 2020 to Jan 31, 2021. At least one other event was received on every one of those 59 days, so data was arriving for other events while none arrived for this one.

On the 33 days that do have data, only 71 `view_item_list` events were received in total. The check results do not include daily counts, and they do not include counts for other events to compare against. So it is not known whether the days with data are complete.

The gaps appear on and off from Nov 12, 2020, and the longest stretch with no data runs from Dec 13, 2020 to Jan 2, 2021. Two related events, `add_to_cart` and `select_item`, also have no data on some of the same days. This overlap does not prove that the three gaps have the same cause.

The check results show only what was received. They do not show whether people viewed product lists on the days with no rows, or whether views happened but were not recorded.

## Evidence (Nov 1, 2020 to Jan 31, 2021)
- **Check:** automated missing-days check. An event is flagged for any day in the data period when it has no rows while other events arrived.
- **Overall:** 59 of 92 days have no `view_item_list` data. 71 events were received on the 33 days with data.
- **Other events:** at least one other event was received on every day with no `view_item_list` data. These events have data on every day of the period: `add_payment_info`, `add_shipping_info`, `begin_checkout`, `click`, `first_visit`, `page_view`, `purchase`, `scroll`, `select_promotion`, `session_start`, `user_engagement`, `view_item`, `view_promotion`, `view_search_results`.
- **Dates with `view_item_list` data:**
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
- **Dates with no `view_item_list` data:**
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
- **`add_to_cart`:**
  - It has no data on 4 of the same days: Nov 12, 2020 to Nov 14, 2020, and Nov 24, 2020.
  - Across the whole period, it has no data on 18 days when other events arrived.
  - The check results do not list its other missing days.
- **`select_item`:**
  - It has no data on 6 of the same days: Nov 12, 2020 to Nov 14, 2020; Nov 16, 2020 to Nov 17, 2020; and Nov 19, 2020.
  - Across the whole period, it has no data on 22 days when other events arrived.
  - The check results do not list its other missing days.

## Impact
The tracking plan sets the severity to High. According to the tracking plan, this event is used for:
- product list views
- the list-to-product funnel step

With no data on 59 of 92 days, the following cannot be trusted for this period:
- product list view counts
- any conversion rate through the list-to-product funnel step

Any trend over time will also be misleading. Days with no rows could look like days when nobody viewed a product list. The check results cannot tell those two situations apart.

The days that do have data should not be treated as complete either. The check results show only that rows arrived on those days, not that every view was recorded.

`select_item` and `add_to_cart` also have missing days, some of which overlap with this event. Any analysis that uses these events together may be affected further.

## Suggested next steps
- Confirm whether `view_item_list` is expected to be sent every time a product list is shown. If it is expected only on certain pages or lists, document which ones.
- Check release and tracking change history for this event, starting from Nov 12, 2020. This is the first day with no data. Look for any changes that line up with the days data stopped and restarted.
- Find out whether the events were never sent from the site, or were sent but lost or delayed before reaching the data. If they can be recovered, re-pull the affected days and check whether rows appear.
- Get the full lists of missing days for `add_to_cart` and `select_item`. Investigate them as separate issues unless a shared cause is confirmed.
- Pause use of the list-to-product funnel step and product list view reporting for this period until the gaps are explained.

## Acceptance criteria
- `view_item_list` has rows on every day of the period on which other events arrived. Alternatively, each remaining day with no rows has a documented and confirmed explanation.
- The cause of the missing days is confirmed and recorded on this ticket.
- Anyone using the list-to-product funnel step or product list views for Nov 1, 2020 to Jan 31, 2021 is told which days are affected.