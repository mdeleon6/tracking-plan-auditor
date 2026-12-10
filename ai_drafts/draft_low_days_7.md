# `select_item` events on Nov 23, 2020 were 16.6% of the typical count

**Event:** select_item
**Found by:** · **Date found:** · **Severity:** Low

## Description
An automated low-volume check found one day with an unusually low count of `select_item` events within the period Nov 1, 2020 to Jan 31, 2021. On Nov 23, 2020, 59 events were received. The typical count for that day is 356, so the day reached 16.6% of typical.

The check flags a day when an event's count falls below 50% of its typical count. "Typical" means the median count for the same weekday across the period.

The check results show only what was received. They do not show whether fewer items were actually selected that day or whether events were sent but not received. The cause is not known.

## Evidence (Nov 1, 2020 – Jan 31, 2021)
- Nov 23, 2020: 59 `select_item` events, typical 356, 16.6% of typical.
- Nov 23, 2020 is not on the holiday calendar in the tracking plan.
- This is the only day flagged for `select_item` alone in this check.
- **Related but out of scope:**
  - `select_item` was also below threshold on Dec 31, 2020, when many events dropped together. The holiday calendar lists this date as New Year's Eve, widely observed. That day is covered in a separate multi-event ticket.
  - `select_item` has no rows from Nov 1, 2020 to Nov 22, 2020, while other events arrived on those days. Those days are covered in a separate missing-day ticket.
  - The check results do not show whether either of these problems is connected to Nov 23, 2020.

## Impact
According to the tracking plan, `select_item` is used for product list click-through rate and item selection reporting. If the low count on Nov 23, 2020 does not reflect real user behavior, then for that day:
- Item selection reporting would be understated.
- Product list click-through rate would be understated.

The same applies to any total or rate covering a period that includes this day. The check results do not include numbers to measure how much longer-period figures would change.

The severity is Low for three reasons:
- Only one day is affected.
- The tracking plan uses `select_item` only for click-through and selection reporting. It is not used for revenue, orders, units sold or conversion rates.
- The tracking plan rates a complete stop of this event as Medium. A partial drop on a single day affects less than a complete stop would.

## Suggested next steps
- Find out whether anything changed in how `select_item` is sent or collected around Nov 23, 2020, such as a release, a configuration change or a collection outage.
- Compare the Nov 23, 2020 count with the events that usually come before and after `select_item`, such as product list views. This would show whether the drop also appears in those events or is limited to `select_item`.
- Check whether the low count on Nov 23, 2020 is connected to the period with no `select_item` rows (Nov 1, 2020 to Nov 22, 2020), which is covered in the separate missing-day ticket. Any connection is possible but unconfirmed.
- Until this is resolved, add a note to product list click-through rate and item selection reports that cover Nov 23, 2020.

## Acceptance criteria
- The reason for the low `select_item` count on Nov 23, 2020 is identified and recorded. It is confirmed either as real user behavior or as a data collection problem.
- If it was a data collection problem, either:
  - the missing events are recovered and the day's count is no longer flagged by the low-volume check, or
  - Nov 23, 2020 is marked as incomplete in the reports that use `select_item`.