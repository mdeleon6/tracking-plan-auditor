# No `refund` events received from Nov 1, 2020 to Jan 31, 2021, although the tracking plan lists the event as active

**Event:** refund
**Found by:**  · **Date found:**  · **Severity:** High

## Description
The tracking plan lists `refund` as an active event. However, not a single `refund` row was received anywhere in the data between Nov 1, 2020 and Jan 31, 2021. The automated planned-events check flagged it. This check looks for events that the tracking plan marks as active but that never appear in the data.

The check results only show what was received. They do not show whether any refunds actually took place in this period, so a count of 0 rows cannot be read as "there were no refunds." No cause has been confirmed.

## Evidence (Nov 1, 2020 – Jan 31, 2021)
- Check: planned events.
- Status in the tracking plan: active.
- `refund` rows received in the whole period: 0.
- According to the tracking plan, the event is used in two places: refunds and net revenue.
- The check results contain nothing about a start date for this event, whether it was ever received before Nov 1, 2020, or any other records of refunds.

## Impact
Net revenue is a key business number, and according to the tracking plan it depends on this event. For this period, net revenue figures and refund reporting that are built from this data cannot be trusted. If refunds did happen in this period, they are not reflected in that reporting. The check results cannot tell us whether they happened.

The tracking plan sets the severity to High. This matches the impact, because net revenue is a key business number.

## Suggested next steps
- Ask the tracking plan owner to confirm that `refund` is meant to be live for Nov 1, 2020 to Jan 31, 2021, and from what date it was expected to be sent.
- Compare against any separate record of refunds the business keeps for this period. This will show whether refunds actually occurred and were not received, or whether none occurred.
- Check whether refunds could be arriving under a different event name or inside another event. This is a possible explanation only and has not been confirmed.
- Identify the reports and dashboards that show net revenue or refunds for this period, and flag them to their owners until this ticket is resolved.

## Acceptance criteria
- The ticket records one of two outcomes. Either the `refund` event is confirmed to be sent whenever a refund occurs, or it is confirmed that no refunds occurred in Nov 1, 2020 to Jan 31, 2021, backed by a source outside this data.
- If the event was not live in this period, the tracking plan status is corrected and net revenue reporting for the period carries a note about the gap.
- After a fix, the planned-events check no longer flags `refund` for new data.