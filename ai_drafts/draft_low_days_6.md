# `purchase` volume fell below 50% of typical on 7 days between Nov 1, 2020 and Jan 31, 2021

**Event:** purchase
**Found by:** · **Date found:**
**Severity:** High

## Description
The automated low-volume check flagged 7 days where fewer `purchase` events were received than usual. On each of these days, the count was below 50% of the typical count. The typical count is the median for the same weekday across the data period, Nov 1, 2020 to Jan 31, 2021.

On the flagged days, between 40.0% and 48.3% of the typical number of purchases were received. Four of the flagged dates fall close together: Jan 5, Jan 6, Jan 7 and Jan 8, 2021.

The check results only show how many events were received. They cannot show whether fewer purchases actually happened on these days, or whether purchases happened but were not recorded. The cause of the drops has not been confirmed.

None of the 7 flagged dates has a holiday name in the check results. According to the check results, this means none of them is on the tracking plan's holiday calendar.

## Evidence (Nov 1, 2020 – Jan 31, 2021)
- Check: low volume. A day is flagged when an event's count is below 50% of the median count for that weekday.
- Number of flagged days for `purchase`: 7.
- Nov 5, 2020: 26 events, typical 54, 48.1% of typical.
- Dec 29, 2020: 24 events, typical 60, 40.0% of typical.
- Jan 2, 2021: 14 events, typical 31, 45.2% of typical.
- Jan 5, 2021: 29 events, typical 60, 48.3% of typical.
- Jan 6, 2021: 31 events, typical 67, 46.3% of typical.
- Jan 7, 2021: 26 events, typical 54, 48.1% of typical.
- Jan 8, 2021: 34 events, typical 79, 43.0% of typical.
- `purchase` was also below the threshold on 6 more days, when many events dropped together. Those days are not part of this ticket. They are covered in a separate multi-event ticket:
  - Dec 24, 2020 (Christmas Eve, widely observed)
  - Dec 25, 2020 (Christmas Day, widely observed)
  - Dec 31, 2020 (New Year's Eve, widely observed)
  - Jan 1, 2021 (New Year's Day, widely observed)
  - Jan 4, 2021
  - Jan 18, 2021 (Martin Luther King Jr. Day, US only)

## Impact
According to the tracking plan, `purchase` is used for orders, revenue, conversion rate, and revenue and conversion by country and platform.

Orders, revenue and conversion rate are key business numbers. On the 7 flagged days, these numbers cannot be trusted until the cause of the drop is known:
- If purchases happened but were not recorded, these numbers are understated on those days.
- If the drop reflects fewer real purchases, the numbers may be accurate.

The check results cannot tell these two cases apart. This is why the severity is High.

The country and platform breakdowns of revenue and conversion are also affected on these days.

The tracking plan rates `purchase` as High if the event stopped arriving entirely. In this case the event did not stop: some events were received on every flagged day. The High rating here is based on what the drop could affect, not on the plan's rating.

This ticket only shows that volume was low on the flagged days. It does not show that the data on the other days is complete.

## Suggested next steps
- Compare purchase counts on the 7 flagged days with an independent record of orders, if one exists. This would show whether purchases were lost from tracking or whether fewer purchases happened.
- Find out whether any tracking, app or site changes were released around Nov 5, 2020, Dec 29, 2020 and Jan 2–8, 2021, especially for the dates Jan 5, Jan 6, Jan 7 and Jan 8, 2021.
- Break down the flagged days by country and platform to see whether the drop is limited to one segment.
- Ask the teams who own purchases whether any known business event could explain lower purchases on these dates, such as a promotion ending, stock issues or an outage. Treat any answer as unconfirmed until it is checked against data.
- Check whether other events were also low on these 7 dates. This would show whether the drop is specific to `purchase`.

## Acceptance criteria
- Each of the 7 flagged days is either:
  - confirmed as real lower purchase activity, with supporting evidence from a source independent of this tracking, or
  - corrected, so that the missing purchases are recovered and the low-volume check no longer flags the day.
- If a day cannot be resolved, reports for orders, revenue and conversion rate that include that day carry a note that `purchase` volume on that day may be incomplete.