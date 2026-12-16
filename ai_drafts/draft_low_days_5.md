# `click` events fell below 50% of typical daily volume on 13 days in the data period Nov 1, 2020 to Jan 31, 2021

**Event:** click
**Found by:**  · **Date found:** 
**Severity:** Low

## Description
An automated low-volume check flagged 13 days on which fewer `click` events were received than usual. The check flags a day when the event's count falls below 50% of its typical count. Here, "typical" means the median count for that weekday.

The check covers Nov 1, 2020 to Jan 31, 2021. The first flagged day is Dec 26, 2020 and the last is Jan 31, 2021. None of the 13 flagged dates has a holiday name in the check results.

`click` was also below threshold on 5 other days when many events dropped together. Those days are not part of this ticket. A separate multi-event ticket covers them.

The check results do not explain why volume was low. They only show how many events were received. They do not show whether fewer clicks actually happened or whether clicks happened but were not recorded.

## Evidence (Nov 1, 2020 to Jan 31, 2021)
- Check: low volume. A day is flagged when the count is below 50% of the median for that weekday.
- Number of flagged days: 13.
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
- The following days are excluded from this ticket and covered in the separate multi-event ticket. Holiday names and locations come from the tracking plan's holiday calendar:
  - Dec 24, 2020: Christmas Eve, widely observed
  - Dec 25, 2020: Christmas Day, widely observed
  - Jan 1, 2021: New Year's Day, widely observed
  - Jan 4, 2021: no holiday listed
  - Jan 18, 2021: Martin Luther King Jr. Day, observed in the US only
- The check results do not include:
  - the total number of `click` events for the period
  - which data the weekday medians were calculated from
  - whether any other events were also low on the 13 flagged days

## Impact
According to the tracking plan, `click` is used in outbound link reporting. On the 13 flagged days, those reports will show fewer clicks than usual. It is unknown whether that reflects real user behavior or a tracking gap.

The counts involved are small. For example, Jan 17, 2021 had 1 event against a typical 8. The total number of clicks for the period is missing from the check results, so the flagged days cannot be expressed as a share of all clicks.

Severity is Low for two reasons:
- `click` feeds only outbound link reporting. No key business number, such as revenue, orders, units sold or conversion rates, depends on it.
- The tracking plan rates the loss of this event as Low even if it stopped arriving entirely. A partial drop on individual days should not rate higher than that.

## Suggested next steps
- Find out whether anything that affects outbound links, such as a page, link placement or tracking setup, changed on or around the flagged dates. Any connection to the low counts is possible but unconfirmed.
- Check whether other events were also low on the 13 flagged days. This would show whether the drop is specific to `click`.
- Find out whether any decisions or regular reports rely on outbound link numbers for these dates. If none do, record that and consider closing as accepted.
- Request the total `click` count for Nov 1, 2020 to Jan 31, 2021 so the scale of the drop can be understood.

## Acceptance criteria
- Each of the 13 flagged days is either:
  - confirmed as real lower click activity, with the supporting evidence recorded, or
  - confirmed as a tracking gap, with the cause documented.
- If any flagged day is confirmed as a tracking gap, outbound link reporting for that day is either corrected or clearly labeled as incomplete.