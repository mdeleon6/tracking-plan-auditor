# Low volume across 13 events on 7 days from Dec 24, 2020 to Jan 18, 2021, including `purchase` on 6 days

**Event:** multiple events
**Found by:** · **Date found:**
**Severity:** High

## Description
An automated check found 7 days in the data period (Nov 1, 2020 to Jan 31, 2021) where 5 or more events each arrived at less than 50% of their typical count. The typical count is the median for that weekday. Across those 7 days, 13 different events were affected.

The check results show the drops but not their cause. They do not show whether the drops reflect real changes in user activity or events that were not received. Both explanations are still open.

Four of the affected events are rated High in the tracking plan:

- `purchase`
- `add_payment_info`
- `add_shipping_info`
- `begin_checkout`

`purchase` was below the threshold on 6 of the 7 days. `add_payment_info` and `add_shipping_info` were below it on all 7.

## Evidence (Nov 1, 2020 – Jan 31, 2021)
**Number of listed days each event was below threshold (out of 7):**
- 7 days: `add_payment_info`, `add_shipping_info`, `view_item`
- 6 days: `purchase`
- 5 days: `click`, `user_engagement`, `view_promotion`
- 3 days: `scroll`
- 2 days: `page_view`
- 1 day: `begin_checkout`, `select_item`, `select_promotion`, `view_search_results`

**Each listed day, with each affected event's count as a percentage of its typical count:**
- **Dec 24, 2020** (Christmas Eve, on the tracking plan's holiday calendar, observed widely): 8 events: `add_payment_info` 34.6%, `add_shipping_info` 32.3%, `click` 27.3%, `page_view` 45.3%, `purchase` 42.6%, `user_engagement` 43.0%, `view_item` 46.1%, `view_promotion` 46.4%
- **Dec 25, 2020** (Christmas Day, observed widely): 9 events: `add_payment_info` 24.9%, `add_shipping_info` 25.3%, `click` 46.7%, `page_view` 37.9%, `purchase` 21.5%, `scroll` 37.2%, `user_engagement` 35.0%, `view_item` 31.4%, `view_promotion` 37.7%
- **Dec 30, 2020** (not on the holiday calendar): 5 events: `add_payment_info` 32.1%, `add_shipping_info` 37.5%, `user_engagement` 42.8%, `view_item` 35.0%, `view_promotion` 45.7%. `purchase` is not listed for this day.
- **Dec 31, 2020** (New Year's Eve, observed widely): 9 events: `add_payment_info` 44.1%, `add_shipping_info` 43.1%, `purchase` 46.3%, `scroll` 41.1%, `select_item` 39.9%, `select_promotion` 46.7%, `user_engagement` 36.5%, `view_item` 33.3%, `view_promotion` 39.6%
- **Jan 1, 2021** (New Year's Day, observed widely): 10 events: `add_payment_info` 17.5%, `add_shipping_info` 20.1%, `begin_checkout` 42.3%, `click` 13.3%, `purchase` 17.7%, `scroll` 35.4%, `user_engagement` 34.3%, `view_item` 28.7%, `view_promotion` 38.5%, `view_search_results` 49.7%
- **Jan 4, 2021** (not on the holiday calendar): 5 events: `add_payment_info` 36.2%, `add_shipping_info` 28.9%, `click` 20.0%, `purchase` 30.2%, `view_item` 44.8%
- **Jan 18, 2021** (Martin Luther King Jr. Day, observed in the US only): 5 events: `add_payment_info` 31.9%, `add_shipping_info` 35.5%, `click` 40.0%, `purchase` 35.8%, `view_item` 41.3%

**Not included in the check results:**
- The actual event counts and typical counts for each day.
- Revenue amounts.
- Any breakdown by country or platform.

## Impact
According to the tracking plan, these High-rated events feed key business numbers:

- **`purchase`:** orders, revenue, conversion rate, and revenue and conversion by country and platform.
- **`add_payment_info`, `add_shipping_info` and `begin_checkout`:** the checkout funnel and checkout conversion rate by country and platform.

Until someone confirms whether the low counts reflect real activity, orders, revenue and conversion rate cannot be trusted for the 6 days where `purchase` was below threshold. For the same reason, checkout funnel and checkout conversion figures cannot be trusted for the listed days. Because these are key business numbers, this ticket is rated **High**.

**Possible explanation (unconfirmed):** Five of the 7 days have a holiday next to them in the check results:
- Christmas Eve, Christmas Day, New Year's Eve and New Year's Day, each observed widely.
- Martin Luther King Jr. Day, observed in the US only.

Lower activity on these days is possible, but the check results do not confirm it. Dec 30, 2020 and Jan 4, 2021 are not on the holiday calendar, so no holiday context is available for them.

**Pattern worth noting:** `add_payment_info` and `add_shipping_info` were below threshold on all 7 days, but `begin_checkout` was below threshold on only 1 (Jan 1, 2021). The check results do not explain this difference. It does not show that the events share a cause.

**Other events:** The other affected events are `click`, `page_view`, `scroll`, `select_item`, `select_promotion`, `user_engagement`, `view_item`, `view_promotion` and `view_search_results`. The check results do not say what reporting depends on them.

## Suggested next steps
- **Confirm the `purchase` drops.** For each of the 6 days, compare `purchase` counts with an independent record of orders, if one exists. This would show whether the drops are real activity or events that were not received.
- **Look closely at Dec 30, 2020 and Jan 4, 2021.** Neither is on the holiday calendar, so the holiday explanation is not available for them.
- **Break Jan 18, 2021 down by country.** Martin Luther King Jr. Day is observed in the US only. A breakdown would show whether the drop is concentrated in US traffic. The check results do not include this breakdown.
- **Investigate the checkout funnel gap.** Find out why `add_payment_info` and `add_shipping_info` were below threshold on all 7 days while `begin_checkout` was below threshold on only 1.
- **Get the missing numbers.** Pull the actual daily counts and typical counts for the affected events, plus revenue for the `purchase` days. None of these are in the check results.
- **Ask the tracking plan owner** what reporting depends on the 9 affected events that are not rated High, so their impact can be assessed.

## Acceptance criteria
- Each of the 7 listed days is documented as either real activity, events not received, or still unknown, with the evidence used.
- For any day where events were not received:
  - The data is recovered, or
  - The day is clearly flagged in orders, revenue, conversion and checkout funnel reporting.
- Dec 30, 2020 and Jan 4, 2021 have an explanation recorded, or are flagged as unexplained.
- The tracking plan lists what reporting depends on each affected event that is not rated High.