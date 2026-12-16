# `view_item_list` received 1 event on Nov 18, 2020, against a typical 4

**Event:** view_item_list
**Found by:** · **Date found:** · **Severity:** Low

## Description
The automated low-volume check flagged one day for the `view_item_list` event. On Nov 18, 2020, 1 event was received. The typical count for that day is 4, so the day came in at 25.0% of typical.

The check flags a day when an event's count is below 50% of its typical count. The typical count is the median count for the same weekday. The check results do not say whether the low count reflects real user activity or a tracking problem. They also do not give a cause.

Nov 18, 2020 does not appear on the holiday calendar in the tracking plan.

## Evidence (Nov 1, 2020 to Jan 31, 2021)
- Check: low volume. It flags a day when the count is below 50% of the median count for that weekday.
- Data period checked: Nov 1, 2020 to Jan 31, 2021.
- Number of flagged days: 1.
- Nov 18, 2020: 1 event received, typical 4, 25.0% of typical.
- The check results list many other days in this period when `view_item_list` had no rows while other events arrived. A separate missing-day ticket covers those days, and they are not part of this ticket. The check results do not show whether those days and Nov 18, 2020 share a cause.

## Impact
According to the tracking plan, `view_item_list` is used in product list views and in the list-to-product funnel step. Counts in those reports for Nov 18, 2020 may be lower than they should be. The check results do not show whether the activity actually dropped on that day or whether events were not received.

This ticket is rated Low because it covers a single day and a difference of a few events. That is unlikely to change any decision on its own. The tracking plan rates this event High if it stops arriving entirely. That rating does not apply here, because events were still received on the flagged day. The days with no rows are covered by the separate missing-day ticket. That ticket may need its own severity rating.

The typical count for this day is small (4). With counts this small, a difference of a few events is enough to cross the 50% threshold.

## Suggested next steps
- Check whether the 1 event on Nov 18, 2020 matches real product list activity for that day, or whether `view_item_list` events were sent but not received.
- Review this day alongside the separate missing-day ticket for `view_item_list`. A shared cause is possible but has not been confirmed.
- Decide whether the low-volume check gives useful alerts for an event whose typical daily count is this small.

## Acceptance criteria
- The reason for the low count on Nov 18, 2020 is confirmed and written on this ticket, either as real behavior or as a tracking problem.
- If it is a tracking problem, the missing `view_item_list` events for Nov 18, 2020 are recovered, or the gap is noted in product list view and list-to-product funnel reporting for that date.
- The low-volume check is re-run for Nov 18, 2020 after any fix. The result is either no longer flagged or is accepted as real behavior.