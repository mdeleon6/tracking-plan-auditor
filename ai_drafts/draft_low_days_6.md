# `purchase` count below 50% of typical on 7 days between Nov 5, 2020 and Jan 8, 2021

**Event:** purchase
**Found by:**
**Date found:**
**Severity:** High

## Description
The automated low-volume check flagged 7 days where the number of `purchase` events received was below 50% of the typical count for that day. "Typical" means the median count for the same weekday across the data period, Nov 1, 2020 to Jan 31, 2021.

One flagged day is in November and one is in December. The other five are in January. Four of them are Jan 5, 2021, Jan 6, 2021, Jan 7, 2021 and Jan 8, 2021, so every day from Jan 5, 2021 to Jan 8, 2021 was flagged.

The check results do not say whether purchases actually dropped on these days or whether events were not received. Both remain possible.

The check results do not name a holiday next to any of these 7 days.

## Evidence (Nov 1, 2020 to Jan 31, 2021)
- Check: low volume. A day is flagged when the event's count is below 50% of the median count for that weekday.
- Number of flagged days in this ticket: 7.
- Nov 5, 2020: 26 events, typical 54, 48.1% of typical
- Dec 29, 2020: 24 events, typical 60, 40.0% of typical
- Jan 2, 2021: 14 events, typical 31, 45.2% of typical
- Jan 5, 2021: 29 events, typical 60, 48.3% of typical
- Jan 6, 2021: 31 events, typical 67, 46.3% of typical
- Jan 7, 2021: 26 events, typical 54, 48.1% of typical
- Jan 8, 2021: 34 events, typical 79, 43.0% of typical
- `purchase` was also below the threshold on 6 more days when many events dropped together. A separate multi-event ticket covers those days, so they are not included here:
  - Dec 24, 2020 (Christmas Eve: widely observed)
  - Dec 25, 2020 (Christmas Day: widely observed)
  - Dec 31, 2020 (New Year's Eve: widely observed)
  - Jan 1, 2021 (New Year's Day: widely observed)
  - Jan 4, 2021
  - Jan 18, 2021 (Martin Luther King Jr. Day: US only)
- The check results do not include any of the following:
  - Revenue values.
  - A breakdown by country or platform.
  - Counts for other events on the 7 days in this ticket.

## Impact
According to the tracking plan, `purchase` feeds these reports:
- orders
- revenue
- conversion rate
- revenue and conversion by country and platform

On the 7 flagged days, these numbers cannot be trusted until someone confirms whether the low counts reflect real activity. The same applies to any weekly, monthly or full-period totals that include these days.

This ticket is rated High because `purchase` feeds key business numbers directly: orders, revenue and conversion rate. The tracking plan rates this event High if it stopped arriving entirely. Here, events still arrived but at reduced volume.

Two limits on what the check results show:
- Low counts on a day do not show whether purchases happened or were not recorded.
- Days that were not flagged are not proven complete.

## Suggested next steps
- Compare `purchase` counts on each of the 7 flagged days with an independent record of orders, if one exists. This would show whether purchases really dropped or whether events were not received.
- Check whether other events were also low on these 7 days. The check results only state that these days were not part of the multi-event drop.
- Break down `purchase` on the flagged days by country and platform to see whether the drop is limited to one segment.
- Find out whether any tracking, site or app changes were released on or near Nov 5, 2020, Dec 29, 2020, Jan 2, 2021 or Jan 5, 2021 to Jan 8, 2021. Any link to such a change is possible and unconfirmed.
- If events turn out to be missing, find out whether they can be re-sent or backfilled.

## Acceptance criteria
- Each of the 7 flagged days is either:
  - confirmed as real lower activity using an independent source, with the finding written on this ticket, or
  - corrected, so that a re-run of the low-volume check no longer flags it.
- Any report covering orders, revenue or conversion rate that includes these days carries a note about the flagged days until they are resolved.