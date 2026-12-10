# `click` events were below 50% of their typical daily count on 13 days between Nov 1, 2020 and Jan 31, 2021

**Event:** click
**Found by:** · **Date found:** · **Severity:** Low

## Description
An automated low-volume check flagged 13 days on which the `click` event arrived at less than 50% of its typical count. "Typical" means the median count for the same weekday across the data period, Nov 1, 2020 to Jan 31, 2021. Most of the flagged days are in January 2021.

The check results only show how many `click` events were received. They do not show whether fewer clicks actually happened on these days or whether clicks happened but were not received. The cause has not been confirmed.

The check flagged 5 more days for this event, but those days are covered in a separate multi-event ticket. They are not part of this ticket.

## Evidence (Nov 1, 2020 – Jan 31, 2021)
- Check: low volume. A day is flagged when the event count is below 50% of the median for that weekday.
- Number of flagged days in this ticket: 13.
- Dec 26, 2020: 4 events, typical 9, 44.4% of typical
- Dec 27, 2020: 3 events, typical 8, 37.5% of typical
- Jan 11, 2021: 7 events, typical 15, 46.7% of typical
- Jan 13, 2021: 3 events, typical 13, 23.1% of typical
- Jan 17, 2021: 1 event, typical 8, 12.5% of typical
- Jan 19, 2021: 2 events, typical 16, 12.5% of typical
- Jan 20, 2021: 5 events, typical 13, 38.5% of typical
- Jan 21, 2021: 5 events, typical 11, 45.5% of typical
- Jan 22, 2021: 4 events, typical 15, 26.7% of typical
- Jan 25, 2021: 5 events, typical 15, 33.3% of typical
- Jan 27, 2021: 4 events, typical 13, 30.8% of typical
- Jan 30, 2021: 4 events, typical 9, 44.4% of typical
- Jan 31, 2021: 3 events, typical 8, 37.5% of typical
- None of the 13 dates above has a holiday name in the tracking plan's holiday calendar.
- Excluded from this ticket and covered in a separate multi-event ticket, because many events dropped together on these days:
  - Dec 24, 2020 (Christmas Eve, widely observed)
  - Dec 25, 2020 (Christmas Day, widely observed)
  - Jan 1, 2021 (New Year's Day, widely observed)
  - Jan 4, 2021 (no holiday name)
  - Jan 18, 2021 (Martin Luther King Jr. Day, US only)
  
  These holidays come from the tracking plan's calendar. They may explain the drop on those days, but this is unconfirmed.
- The check results do not include a query, code or link for this check.

## Impact
According to the tracking plan, `click` is used in outbound link reporting. On the 13 flagged days, that reporting will show fewer outbound clicks than usual. It cannot yet be said whether this reflects real user behavior or a tracking problem.

The daily counts involved are small. For example, the typical count is 8 on Jan 17, 2021 and on Jan 31, 2021. With counts this small, a difference of a few events can move a day above or below the 50% threshold.

The severity is Low for three reasons:
- The tracking plan rates this event Low even if it stopped arriving entirely.
- The tracking plan lists only outbound link reporting as a use for this event.
- The check results do not link it to any key business number such as revenue, orders, units sold or conversion rates.

## Suggested next steps
- Confirm with the owner of outbound link reporting whether anyone uses that reporting to make decisions. Also ask whether the flagged days affect any reporting they rely on.
- Look for any tracking, site or release changes around the January 2021 flagged dates. A change of this kind is a possible but unconfirmed explanation.
- Check whether other events were also low on these 13 days. The check results do not say whether they were, and they do not show whether a shared cause exists.
- Check whether `click` events for these days could have arrived late. If the data is re-pulled, compare the new counts to the counts in the check results.
- Review whether a 50% threshold suits an event with typical daily counts this small, so that future flags are meaningful.

## Acceptance criteria
- Each of the 13 flagged days is explained and recorded as either real user behavior or a tracking problem.
- If a tracking problem is found, it is fixed, and `click` counts on later days are no longer flagged by the low-volume check for the same reason.
- Outbound link reporting notes the flagged days until they are explained.