# `view_item_list` received 1 event on Nov 18, 2020, which is 25.0% of its typical count

**Event:** view_item_list
**Found by:** · **Date found:** · **Severity:** Low

## Description
An automated low-volume check flagged one day for the `view_item_list` event. On Nov 18, 2020, 1 event was received. The typical count for that weekday is 4. The check flags a day when an event's count is below 50% of its typical count, and "typical" means the median count for that weekday.

The check results do not say whether this low count reflects real user behavior, partial data delivery, or something else. The cause is unknown.

## Evidence (Nov 1, 2020 – Jan 31, 2021)
- Nov 18, 2020: 1 event, typical 4, 25.0% of typical.
- This is the only day the low-volume check flagged for this event in the data period.
- No holiday name appears next to Nov 18, 2020 in the check results. This means the date is not on the tracking plan's holiday calendar.
- The check results also list many days with no `view_item_list` rows while other events arrived. These include Nov 16, 2020 to Nov 17, 2020 and Nov 19, 2020. Those days are covered in a separate missing-day ticket and are not part of this one. The check results do not show whether those days share a cause with Nov 18, 2020.
- Not in the check results:
  - the total `view_item_list` count for the period
  - typical counts for any other weekday
  - counts for other events on Nov 18, 2020

## Impact
According to the tracking plan, `view_item_list` is used in product list views and in the list-to-product funnel step. Product list view counts and that funnel step may be understated for Nov 18, 2020.

This ticket is rated Low because the problem is a few events on a single day. The flagged day had 1 event against a typical 4, which is unlikely to change any decision on its own.

The tracking plan rates this event High if it stopped arriving entirely. That rating applies to a full stoppage, which is a different scenario from this one. The days with no rows are handled in the separate missing-day ticket.

The 1 event received does not show that the data for Nov 18, 2020 is complete. Figures for this day should not be treated as confirmed.

## Suggested next steps
- Find out whether the low count on Nov 18, 2020 reflects real activity or incomplete delivery. Compare it with other events recorded on the same day.
- Review this day together with the separate missing-day ticket for `view_item_list`, given how close the dates are. Do not assume a shared cause unless one is confirmed.
- Ask the tracking plan owner whether the plan should include a severity rating for partial drops in this event, not only for a full stoppage.

## Acceptance criteria
- The count for Nov 18, 2020 is confirmed as either a true reflection of activity or traced to a data issue.
- If it is a data issue, the cause is documented. Any recoverable events are restored, or the day is clearly marked as incomplete in reporting.
- Any product list view or list-to-product funnel reporting that includes Nov 18, 2020 notes the outcome of this check.