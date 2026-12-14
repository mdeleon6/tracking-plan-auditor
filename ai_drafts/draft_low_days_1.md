# 13 events fell below 50% of their typical daily count on 7 days from Nov 1, 2020 to Jan 31, 2021, including `purchase` on 6 of those days

**Event:** multiple events
**Found by:** · **Date found:** · **Severity:** High

## Description
An automated check found 7 days where 5 or more events each arrived at less than 50% of their typical count. "Typical" means the median count for that weekday. The data period checked was Nov 1, 2020 to Jan 31, 2021. The 7 days listed fall between Dec 24, 2020 and Jan 18, 2021.

Across those 7 days, 13 different events were affected. Four of them are rated High in the tracking plan:
- `add_payment_info`
- `add_shipping_info`
- `begin_checkout`
- `purchase`

`add_payment_info`, `add_shipping_info` and `view_item` were below the threshold on all 7 days. `purchase` was below it on 6 of the 7 days.

The check results only show how many events were received. They do not show whether the activity really dropped on these days or whether events were sent but not received. Five of the 7 days have a holiday name next to them in the check results. This is a possible, unconfirmed explanation for those days only. Dec 30, 2020 and Jan 4, 2021 are not on the tracking plan's holiday calendar.

## Evidence (Nov 1, 2020 – Jan 31, 2021)
- **Check rule:** A day is listed when 5 or more events are each below 50% of the median count for that weekday.
- **Totals:** 7 days listed, 13 different events affected.
- **Days below threshold, out of the 7 days listed:**
  - 7 days: `add_payment_info`, `add_shipping_info`, `view_item`
  - 6 days: `purchase`
  - 5 days: `click`, `user_engagement`, `view_promotion`
  - 3 days: `scroll`
  - 2 days: `page_view`
  - 1 day: `begin_checkout`, `select_item`, `select_promotion`, `view_search_results`

**Each listed day, with each affected event's count as a percentage of its typical count:**
- **Dec 24, 2020** (named in the holiday calendar as Christmas Eve, observed: widely observed). 8 events below threshold:
  - `add_payment_info` 34.6%, `add_shipping_info` 32.3%, `click` 27.3%, `page_view` 45.3%
  - `purchase` 42.6%, `user_engagement` 43.0%, `view_item` 46.1%, `view_promotion` 46.4%
- **Dec 25, 2020** (named in the holiday calendar as Christmas Day, observed: widely observed). 9 events below threshold:
  - `add_payment_info` 24.9%, `add_shipping_info` 25.3%, `click` 46.7%, `page_view` 37.9%, `purchase` 21.5%
  - `scroll` 37.2%, `user_engagement` 35.0%, `view_item` 31.4%, `view_promotion` 37.7%
- **Dec 30, 2020** (not on the holiday calendar). 5 events below threshold:
  - `add_payment_info` 32.1%, `add_shipping_info` 37.5%, `user_engagement` 42.8%, `view_item` 35.0%, `view_promotion` 45.7%
- **Dec 31, 2020** (named in the holiday calendar as New Year's Eve, observed: widely observed). 9 events below threshold:
  - `add_payment_info` 44.1%, `add_shipping_info` 43.1%, `purchase` 46.3%, `scroll` 41.1%, `select_item` 39.9%
  - `select_promotion` 46.7%, `user_engagement` 36.5%, `view_item` 33.3%, `view_promotion` 39.6%
- **Jan 1, 2021** (named in the holiday calendar as New Year's Day, observed: widely observed). 10 events below threshold:
  - `add_payment_info` 17.5%, `add_shipping_info` 20.1%, `begin_checkout` 42.3%, `click` 13.3%, `purchase` 17.7%
  - `scroll` 35.4%, `user_engagement` 34.3%, `view_item` 28.7%, `view_promotion` 38.5%, `view_search_results` 49.7%
- **Jan 4, 2021** (not on the holiday calendar). 5 events below threshold:
  - `add_payment_info` 36.2%, `add_shipping_info` 28.9%, `click` 20.0%, `purchase` 30.2%, `view_item` 44.8%
- **Jan 18, 2021** (named in the holiday calendar as Martin Luther King Jr. Day, observed: US only). 5 events below threshold:
  - `add_payment_info` 31.9%, `add_shipping_info` 35.5%, `click` 40.0%, `purchase` 35.8%, `view_item` 41.3%

**Missing from the check results:**
- The actual event counts and the typical (median) counts behind the percentages.
- The percentages for events that were not below threshold on each listed day.
- Any breakdown by country or platform.
- Any day where fewer than 5 events were below threshold. The check does not list those days.

## Impact
**Severity: High.** `purchase` was below 50% of its typical count on 6 of the 7 listed days. The tracking plan says `purchase` feeds orders, revenue and conversion rate, which are key business numbers. Until it is known whether these drops reflect real activity, those numbers cannot be trusted for:
- Dec 24, 2020
- Dec 25, 2020
- Dec 31, 2020
- Jan 1, 2021
- Jan 4, 2021
- Jan 18, 2021

The checkout funnel and checkout conversion rate by country and platform are also affected:
- `add_payment_info` and `add_shipping_info` were below threshold on all 7 listed days.
- `begin_checkout` was below threshold on Jan 1, 2021.

On Dec 30, 2020, `purchase` was not listed as below threshold, but `add_payment_info` and `add_shipping_info` were. The checkout funnel for that day may not be reliable either.

For the five days with a holiday name, lower activity is a possible, unconfirmed explanation. Jan 18, 2021 is observed in the US only, according to the holiday calendar. If the drop on that day is not limited to US traffic, a holiday would not explain it on its own. The check results do not include a country breakdown to confirm this. Dec 30, 2020 and Jan 4, 2021 have no holiday name, and the check results give no explanation for them.

These drops appearing together on the same days does not prove they share one cause.

## Suggested next steps
- Compare `purchase` counts on the 6 affected days against a record of orders kept outside this tracking. This would show whether orders really dropped or whether `purchase` events were not received.
- Investigate Dec 30, 2020 and Jan 4, 2021 first, since neither day is on the holiday calendar.
- Break down Jan 18, 2021 by country. This would show whether the drop is limited to the US, where the holiday calendar says Martin Luther King Jr. Day is observed.
- For the holiday-named days, check whether drops of this size happened on the same holidays in other periods, if that data is available.
- Pull the actual and typical counts behind each percentage so the size of each drop is recorded.
- Check whether `add_payment_info`, `add_shipping_info` and `purchase` dropped by similar amounts on each day. A gap between funnel steps could point to a problem in one step rather than lower activity overall.

## Acceptance criteria
- Each of the 7 listed days is marked as either a confirmed real drop in activity or a confirmed data collection problem, with the evidence recorded.
- If any day is confirmed as a data collection problem, the missing events are recovered. If they cannot be recovered, that day is flagged in reports of orders, revenue, conversion rate and the checkout funnel.
- The actual and typical counts for every affected event on every listed day are recorded in this ticket.