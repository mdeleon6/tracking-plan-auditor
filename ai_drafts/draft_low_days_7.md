# `select_item` received at 16.6% of its typical count on Nov 23, 2020

**Event:** select_item
**Found by:** · **Date found:**
**Severity:** Medium

## Description
On Nov 23, 2020, only 59 `select_item` events were received. The typical count for that day is 356, so the day reached 16.6% of typical. The automated low-volume check flags any day below 50% of typical, and only this day was flagged for this ticket. "Typical" is the median count for the same weekday.

The check results show only what was received. They cannot tell us whether fewer items were actually selected that day or whether events were sent but not recorded.

## Evidence (Nov 1, 2020 to Jan 31, 2021)
- **Check:** automated low-volume check, run over Nov 1, 2020 to Jan 31, 2021.
- **Nov 23, 2020:** 59 events received, typical count 356, 16.6% of typical.
- **No holiday listed:** the check results give no holiday name for Nov 23, 2020, so the date is not on the tracking plan's holiday calendar.
- **Missing days, covered in a separate ticket:** the check results show no `select_item` rows from Nov 1, 2020 to Nov 22, 2020, while other events did arrive. That stretch is covered in a separate missing-day ticket and is not part of this one.
- **Multi-event day, covered in a separate ticket:** `select_item` was also below threshold on Dec 31, 2020. Many events dropped together that day. The holiday calendar lists that date as New Year's Eve, widely observed. Dec 31, 2020 is covered in a separate multi-event ticket and is not part of this one.
- **Not a multi-event day:** Nov 23, 2020 is not listed as a day when many events dropped together.

## Impact
According to the tracking plan, `select_item` is used in the product list click-through rate and in item selection reporting.

- **Click-through rate:** for Nov 23, 2020, the rate will look lower than usual if the low count does not reflect real behavior. Any period that includes this day will also be affected.
- **Item selection reporting:** totals for that day and for any period that includes it will be affected in the same way.

**Why Medium:** the problem affects a secondary rate and one type of reporting. The check results do not show any key business number, such as revenue, orders or units sold, depending on `select_item`. The tracking plan also rates this event Medium if it stopped arriving entirely.

**Possible link to the missing days (unconfirmed):** the missing-day stretch from Nov 1, 2020 to Nov 22, 2020 and this low day could share a cause. For example, tracking for this event may have been starting up or changing around that time. This is possible but unconfirmed, because problems appearing close together do not prove a shared cause.

## Suggested next steps
- Find out whether anything changed in `select_item` tracking around Nov 23, 2020, such as a release, configuration change or launch of the event. Note whether this links to the missing-day stretch from Nov 1, 2020 to Nov 22, 2020.
- Re-pull or re-check the `select_item` data for Nov 23, 2020 to see whether more events appear.
- Compare Nov 23, 2020 with the other event used to calculate the product list click-through rate. This shows whether only `select_item` was low that day or the related activity was low too.
- Until this is resolved, decide whether click-through rate and item selection reports should exclude or flag Nov 23, 2020.

## Acceptance criteria
- Either the `select_item` count for Nov 23, 2020 is at or above 50% of its typical count of 356 after a re-pull or fix, or the reason for the low count is confirmed and documented.
- Reports using the product list click-through rate or item selection reporting state how Nov 23, 2020 is handled.