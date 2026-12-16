# add_payment_info below 50% of typical volume on 10 days from Dec 26, 2020 to Jan 13, 2021

**Event:** add_payment_info
**Found by:** · **Date found:** · **Severity:** High

## Description
An automated low-volume check flagged the `add_payment_info` event on 10 days in the data period Nov 1, 2020 to Jan 31, 2021. A day is flagged when the event's count is below 50% of its typical count. The typical count is the median count for that weekday.

On the flagged days, between 31.5% and 49.3% of the typical count was received. The check results only show how many events were received. They do not show whether fewer people added payment information or whether events were sent but not received. The cause is not known.

The same event was also below the threshold on 7 more days, when many events dropped at the same time. A separate multi-event ticket covers those days, so they are not part of this ticket.

## Evidence (Nov 1, 2020 to Jan 31, 2021)
- Check: low volume, flagged when the count is below 50% of the median for that weekday.
- Number of flagged days: 10.
- Dec 26, 2020: 40 events, typical 89, 44.9% of typical
- Dec 29, 2020: 67 events, typical 168, 39.9% of typical
- Jan 2, 2021: 28 events, typical 89, 31.5% of typical
- Jan 3, 2021: 33 events, typical 73.5, 44.9% of typical
- Jan 5, 2021: 58 events, typical 168, 34.5% of typical
- Jan 6, 2021: 93 events, typical 193, 48.2% of typical
- Jan 7, 2021: 67 events, typical 136, 49.3% of typical
- Jan 8, 2021: 81 events, typical 189, 42.9% of typical
- Jan 9, 2021: 42 events, typical 89, 47.2% of typical
- Jan 13, 2021: 92 events, typical 193, 47.7% of typical
- None of these 10 dates has a holiday name in the check results. This means none of them is on the holiday calendar in the tracking plan.
- These days are covered in the separate multi-event ticket, not here:
  - Dec 24, 2020 (Christmas Eve, widely observed)
  - Dec 25, 2020 (Christmas Day, widely observed)
  - Dec 30, 2020
  - Dec 31, 2020 (New Year's Eve, widely observed)
  - Jan 1, 2021 (New Year's Day, widely observed)
  - Jan 4, 2021
  - Jan 18, 2021 (Martin Luther King Jr. Day, US only)

## Impact
According to the tracking plan, `add_payment_info` is used in the checkout funnel and in the checkout conversion rate by country and platform. Checkout conversion rate is a key business number. If the low counts come from events that were not received, the funnel and the conversion rate for these 10 days would be wrong. That is why this ticket is rated High. Until the cause is known, the checkout funnel and checkout conversion rate for these days cannot be trusted.

The tracking plan rates this event High if it stopped arriving entirely. The event did not stop on these days. Rows were still received on every flagged day. However, receiving rows does not show that the counts are complete.

The cause has not been confirmed. One possible explanation is a real drop in shoppers reaching the payment step. Another possible explanation is a tracking or data collection problem. Neither has been confirmed. The check results do not show which countries or platforms are affected.

## Suggested next steps
- For each flagged day, compare `add_payment_info` with the checkout funnel steps before and after it. This will show whether the whole funnel dropped or only this step.
- Split the flagged days by country and platform, since the conversion rate is reported that way. This will show whether the drop is limited to one country or platform.
- Check whether any releases or tracking changes affecting the payment step happened around these dates. There is no information on this in the check results.
- Check whether any events for these days arrived late, and re-run the low-volume check after any re-pull.
- Coordinate with the owner of the separate multi-event ticket in case the findings there also apply to these 10 days.

## Acceptance criteria
- Each of the 10 flagged days is explained and documented as either real behavior or a tracking problem.
- If any day is a tracking problem, the missing events are restored. If they cannot be restored, the day is clearly marked or excluded in the checkout funnel and checkout conversion rate reporting.
- After any fix, the low-volume check no longer flags `add_payment_info` on days caused by a tracking problem.