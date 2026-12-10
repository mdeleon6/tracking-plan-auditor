# `add_shipping_info` fell below 50% of its typical daily count on 12 days between Dec 26, 2020 and Jan 15, 2021

**Event:** add_shipping_info
**Found by:** · **Date found:** · **Severity:** High

## Description
An automated low-volume check flagged the `add_shipping_info` event on 12 days in the period Nov 1, 2020 to Jan 31, 2021. On each of these days, the number of events received was below 50% of the typical count. "Typical" means the median count for that day of the week. The lowest flagged days received 32.4% of typical, and the highest received 49.4%.

The check results only show how many events were received. They do not show whether fewer shipping steps actually happened on these days or whether events were sent but not received. The cause is not known.

No holiday is named next to any of these 12 dates in the check results. None of them are on the tracking plan's holiday calendar.

## Evidence (Nov 1, 2020 – Jan 31, 2021)
- Dec 26, 2020: 48 events, typical 148 (32.4% of typical)
- Dec 28, 2020: 101 events, typical 211 (47.9% of typical)
- Dec 29, 2020: 80 events, typical 233 (34.3% of typical)
- Jan 2, 2021: 48 events, typical 148 (32.4% of typical)
- Jan 3, 2021: 51 events, typical 129.5 (39.4% of typical)
- Jan 5, 2021: 88 events, typical 233 (37.8% of typical)
- Jan 6, 2021: 116 events, typical 248 (46.8% of typical)
- Jan 8, 2021: 105 events, typical 269 (39.0% of typical)
- Jan 9, 2021: 58 events, typical 148 (39.2% of typical)
- Jan 10, 2021: 58 events, typical 129.5 (44.8% of typical)
- Jan 11, 2021: 94 events, typical 211 (44.5% of typical)
- Jan 15, 2021: 133 events, typical 269 (49.4% of typical)

The check results also list 7 more days when this event was below the threshold. Many other events dropped on those days too, so they are covered in a separate multi-event ticket and are not part of this one:
- Dec 24, 2020 (Christmas Eve: widely observed)
- Dec 25, 2020 (Christmas Day: widely observed)
- Dec 30, 2020
- Dec 31, 2020 (New Year's Eve: widely observed)
- Jan 1, 2021 (New Year's Day: widely observed)
- Jan 4, 2021
- Jan 18, 2021 (Martin Luther King Jr. Day: US only)

The check results do not include the following:
- Counts for other events on the 12 days in this ticket.
- Counts for days that were not flagged.
- Whether other checkout events also dropped on these days.

## Impact
The tracking plan uses `add_shipping_info` in two places:
- the checkout funnel
- checkout conversion rate by country and platform

If the low counts on these 12 days are caused by missing data, then checkout conversion rate and the checkout funnel cannot be trusted on those days. This applies to the overall funnel and to the breakdowns by country and platform. Any total or trend that includes these days would also be affected.

Checkout conversion rate is a key business number. That is why this ticket is rated High.

The tracking plan gives this event a High rating if it stops arriving entirely. In this case the event did not stop, it dropped on 12 days. The High rating here was chosen separately, based on what the drop affects, and is not taken from the plan.

The check results cannot show whether the drops reflect real customer behavior or a tracking problem. Until that is known, results for these days should be treated as uncertain.

## Suggested next steps
- Compare `add_shipping_info` counts on the 12 flagged days with the checkout steps just before and just after it in the funnel. This shows whether only this event dropped or the whole checkout flow dropped.
- Check whether any release, configuration change or outage affected checkout or shipping-info tracking during Dec 26, 2020 – Jan 15, 2021.
- Split the flagged days by country and platform to see whether the drop is limited to particular ones. The tracking plan uses both breakdowns for this event.
- Coordinate with the owner of the separate multi-event ticket. If a tracking cause is found there, check whether it also applies to these 12 days.

## Acceptance criteria
- Each of the 12 flagged days is marked as either a confirmed real drop in activity or a confirmed tracking problem, with the evidence recorded.
- For any day confirmed as a tracking problem, one of these is done:
  - the missing events are recovered, or
  - the day is marked as unreliable in checkout funnel and checkout conversion rate reporting, including the breakdowns by country and platform.
- If a tracking cause is confirmed and fixed, the low-volume check no longer flags `add_shipping_info` for that cause on later days.