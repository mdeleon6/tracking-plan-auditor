# `view_item` volume below 50% of typical on Dec 29, 2020 and Jan 2, 2021

**Event:** view_item
**Found by:** · **Date found:** 
**Severity:** Medium

## Description
The automated low-volume check flagged 2 days where the `view_item` event arrived at below 50% of its usual level. The check compares each day's count with the median count for the same weekday. On Dec 29, 2020, `view_item` was at 44.2% of typical. On Jan 2, 2021, it was at 44.7% of typical.

These two days are separate from 7 other days when `view_item` was also low. On those 7 days, many events dropped together, so they are covered in a separate multi-event ticket. The two days in this ticket are not on the tracking plan's holiday calendar.

The check results do not show why volume was low. They also do not show whether fewer product views actually happened or whether events were sent but not received. Both are possible, and neither is confirmed.

## Evidence (Nov 1, 2020 – Jan 31, 2021)
- **Check:** low volume. A day is flagged when an event's count is below 50% of its typical count. Typical means the median for that weekday.
- **Flagged days:** 2.
- **Dec 29, 2020:** 2308 events, typical 5222, 44.2% of typical. Not on the holiday calendar.
- **Jan 2, 2021:** 1390 events, typical 3113, 44.7% of typical. Not on the holiday calendar.
- **Days covered in the separate multi-event ticket:** `view_item` was also below threshold on these 7 days, when many events dropped together:
  - Dec 24, 2020 (Christmas Eve: widely observed)
  - Dec 25, 2020 (Christmas Day: widely observed)
  - Dec 30, 2020
  - Dec 31, 2020 (New Year's Eve: widely observed)
  - Jan 1, 2021 (New Year's Day: widely observed)
  - Jan 4, 2021
  - Jan 18, 2021 (Martin Luther King Jr. Day: US only)
- **Information missing from the check results:**
  - Counts for other events on Dec 29, 2020 and Jan 2, 2021.
  - A breakdown of the flagged days by country or platform.
  - Whether these days were ever reloaded or received late data.

## Impact
According to the tracking plan, `view_item` is used for:
- product views
- view-to-cart rate
- product performance by country and platform

On the two flagged days, product view counts are below 50% of their usual level. Any view-to-cart rate for those days may be distorted, because the number of views it is based on may be incomplete. Product performance by country and platform may also be skewed for those days. The check results do not show whether the drop was spread evenly or concentrated in certain countries or platforms.

The severity is Medium because the uses the tracking plan lists for `view_item` are secondary metrics and breakdowns. The tracking plan does not list revenue, orders, units sold or purchase conversion among its uses. The tracking plan also rates a complete stop of this event as Medium. This problem is a partial drop on two days, so a higher rating does not apply.

## Suggested next steps
- Break down `view_item` on Dec 29, 2020 and Jan 2, 2021 by platform and by country. This shows whether the drop was limited to one platform or region.
- Compare other events on these two days, especially cart events. This shows whether only `view_item` was low or whether overall site activity was lower. The answer helps separate a tracking problem from a real drop in browsing.
- Check for any site, app or tracking changes on or near these two dates.
- Check whether any `view_item` data for these days arrived late or could be reloaded.
- Confirm with the owners of view-to-cart reporting whether these two days appear in reports that people act on.

## Acceptance criteria
- The reason for the low counts on Dec 29, 2020 and Jan 2, 2021 is identified and documented. The documentation states whether it was a tracking problem or real user behavior.
- If it was a tracking problem, one of the following is done:
  - The counts are restored to at least 50% of typical, or
  - Both days are marked as unreliable for product views, view-to-cart rate and product performance by country and platform.
- If the reason cannot be found, both days are marked in reporting as having low `view_item` volume with no known cause.