# `add_shipping_info` fell below 50% of typical volume on 12 days between Dec 26, 2020 and Jan 15, 2021

**Event:** add_shipping_info
**Found by:** · **Date found:** · **Severity:** High

## Description
An automated low-volume check flagged the `add_shipping_info` event on 12 days in the data period Nov 1, 2020 to Jan 31, 2021. The check flags a day when the event's count is below 50% of its typical count. "Typical" means the median count for that weekday.

On the 12 flagged days, the event arrived at between 32.4% and 49.4% of its typical count. The first flagged day is Dec 26, 2020 and the last is Jan 15, 2021. The flagged days are not continuous.

The check results only show how many events were received. They cannot show whether fewer people added shipping info on these days, or whether events were sent but not received. The cause is not known.

The event was also below threshold on 7 other days when many events dropped at the same time. A separate multi-event ticket covers those days, so this ticket does not cover them.

## Evidence (Nov 1, 2020 – Jan 31, 2021)
- Number of flagged days: 12.
- Dec 26, 2020: 48 events, typical 148, 32.4% of typical.
- Dec 28, 2020: 101 events, typical 211, 47.9% of typical.
- Dec 29, 2020: 80 events, typical 233, 34.3% of typical.
- Jan 2, 2021: 48 events, typical 148, 32.4% of typical.
- Jan 3, 2021: 51 events, typical 129.5, 39.4% of typical.
- Jan 5, 2021: 88 events, typical 233, 37.8% of typical.
- Jan 6, 2021: 116 events, typical 248, 46.8% of typical.
- Jan 8, 2021: 105 events, typical 269, 39.0% of typical.
- Jan 9, 2021: 58 events, typical 148, 39.2% of typical.
- Jan 10, 2021: 58 events, typical 129.5, 44.8% of typical.
- Jan 11, 2021: 94 events, typical 211, 44.5% of typical.
- Jan 15, 2021: 133 events, typical 269, 49.4% of typical.
- None of these 12 dates has a holiday name in the check results, so none of them is on the tracking plan's holiday calendar.
- The 7 days covered by the separate multi-event ticket are:
  - Dec 24, 2020 (Christmas Eve: widely observed)
  - Dec 25, 2020 (Christmas Day: widely observed)
  - Dec 30, 2020
  - Dec 31, 2020 (New Year's Eve: widely observed)
  - Jan 1, 2021 (New Year's Day: widely observed)
  - Jan 4, 2021
  - Jan 18, 2021 (Martin Luther King Jr. Day: US only)
- The check results do not include:
  - the total event count for the period
  - a split by country or platform
  - counts for other checkout events on the flagged days

## Impact
According to the tracking plan, `add_shipping_info` is used in the checkout funnel and in the checkout conversion rate by country and platform.

The checkout conversion rate is a key business number. On the 12 flagged days, it is not known whether the low counts reflect real behavior or lost tracking. Until the cause is known, the checkout funnel and the checkout conversion rate cannot be trusted for these days. Any period that includes these days is also affected. This is why the severity is High.

The tracking plan rates the case where this event stops arriving entirely as High. This ticket covers a partial drop, not a total loss.

Possible causes, none of them confirmed:
- A tracking or collection problem on these days.
- A real drop in shoppers reaching the shipping step.

The flagged days fall between days that have holiday names in the check results and are covered by the separate ticket. This is context only. It does not show that the drops on the 12 flagged days have the same cause as the drops on those holiday days. It also does not show that the drops on these 12 days are related to each other.

## Suggested next steps
- Find out whether any change was made to checkout tracking or to the shipping step in the period that contains the flagged days.
- Compare the flagged days with the checkout funnel steps before and after `add_shipping_info`. This will show whether the drop affects only this event or the whole funnel. The check results do not include these counts.
- Split the flagged days by country and platform. This will show whether the drop is concentrated in one segment. The check results do not include this split.
- Coordinate with the owner of the separate multi-event ticket. Confirm whether the findings there apply to any of these 12 days.
- Record the total `add_shipping_info` count for the data period. This number is missing from the check results.

## Acceptance criteria
- The cause of the low counts on each of the 12 flagged days is identified and documented as either real behavior or a tracking problem.
- If the cause is a tracking problem:
  - It is fixed.
  - The affected days are either backfilled or clearly marked in the checkout funnel and checkout conversion rate reporting.
- If the cause is real behavior, this is documented, so that future low-volume flags for similar days can be explained.