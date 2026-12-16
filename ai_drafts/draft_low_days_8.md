# `view_item` volume below 50% of typical on Dec 29, 2020 and Jan 2, 2021

**Event:** view_item
**Found by:** · **Date found:**
**Severity:** Medium

## Description
An automated low-volume check flagged 2 days where the `view_item` event arrived at less than half of its usual daily count: Dec 29, 2020 and Jan 2, 2021. Received volume was 44.2% of typical on Dec 29, 2020 and 44.7% of typical on Jan 2, 2021. "Typical" means the median count for that weekday.

These 2 days are covered only in this ticket. The check results also show `view_item` was below threshold on 7 other days, but on those days many events dropped together, so they are covered in a separate multi-event ticket.

The check results only show how many events were received. They do not show whether product viewing really dropped on these days or whether events were sent but not recorded. The cause is not known.

## Evidence (Nov 1, 2020 to Jan 31, 2021)
- Check: low volume. A day is flagged when an event's count is below 50% of the median count for that weekday.
- Dec 29, 2020: 2308 `view_item` events received, typical 5222 (44.2% of typical).
- Jan 2, 2021: 1390 `view_item` events received, typical 3113 (44.7% of typical).
- Neither date has a holiday name in the check results, which means neither is on the tracking plan's holiday calendar.
- `view_item` was also below threshold on these days, which are covered in the separate multi-event ticket: Dec 24, 2020, Dec 25, 2020, Dec 30, 2020, Dec 31, 2020, Jan 1, 2021, Jan 4, 2021 and Jan 18, 2021. Several of these have holiday names in the check results: Dec 24, 2020 (Christmas Eve, widely observed), Dec 25, 2020 (Christmas Day, widely observed), Dec 31, 2020 (New Year's Eve, widely observed), Jan 1, 2021 (New Year's Day, widely observed) and Jan 18, 2021 (Martin Luther King Jr. Day, US only).
- The check results do not include a breakdown by platform or country, counts for other events on Dec 29, 2020 or Jan 2, 2021, or `add_to_cart` counts for these days.

## Impact
According to the tracking plan, `view_item` is used for product views, view-to-cart rate, and product performance by country and platform. On Dec 29, 2020 and Jan 2, 2021, product view counts will appear lower than usual. Any view-to-cart rate that includes these days may be distorted if the low counts do not reflect real behavior. Without a platform or country breakdown, it is not known whether the low volume affects all segments equally or is limited to some. If it is limited to some segments, product performance comparisons by country and platform would also be skewed for these days.

Severity is Medium because the affected numbers are product views and a step in the funnel, not revenue, orders or units sold. Based on the uses listed in the tracking plan, none of those key business numbers depend on `view_item`. The tracking plan also rates a complete loss of `view_item` as Medium, and this problem affects only 2 days.

Some of the days in the separate multi-event ticket have holiday names in the check results. It is possible, but unconfirmed, that lower viewing during this holiday period explains part of the drop on the 2 flagged days. Neither flagged date is on the holiday calendar itself. These 2 days fell below threshold for this event without the wider multi-event drop, so a shared cause with the days in the other ticket should not be assumed.

## Suggested next steps
- Break down `view_item` on Dec 29, 2020 and Jan 2, 2021 by platform and country. This will show whether the drop is spread across all segments or concentrated in one, which would point toward a tracking problem.
- Compare `add_to_cart` and other product events on these 2 days with their typical counts. If those events held steady while `view_item` dropped, the view-to-cart rate for these days is likely unreliable.
- Check whether any `view_item` events for these days arrived late or can be re-pulled.
- Check whether any release or tracking change affected `view_item` around these dates.
- Review the results alongside the separate multi-event ticket. Keep the conclusions separate unless a shared cause is confirmed.

## Acceptance criteria
- For Dec 29, 2020 and Jan 2, 2021, it is confirmed and documented whether the low `view_item` counts reflect real user behavior or a tracking or data issue.
- If it is a tracking or data issue: the missing events are recovered so that both days are at or above 50% of typical, or both days are marked as unreliable for product views, view-to-cart rate and product performance reporting.
- If it is real behavior: both days are noted as expected low-volume days so they are not flagged again without review.