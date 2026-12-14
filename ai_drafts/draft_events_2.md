# No `refund` events received from Nov 1, 2020 to Jan 31, 2021

**Event:** refund
**Found by:** · **Date found:**
**Severity:** High

## Description
The tracking plan lists `refund` as an active event, but no `refund` rows were received at any point from Nov 1, 2020 to Jan 31, 2021. The automated planned-events check flagged it, since it flags any event the plan lists as active that never appears in the data.

The check results only show what was received. They do not show whether any refunds were actually issued in this period, so this ticket cannot say whether refunds happened and were not recorded, or whether no refunds took place. The cause is not known.

## Evidence (Nov 1, 2020 to Jan 31, 2021)
- Rows received for `refund` in the whole period: 0.
- The tracking plan lists `refund` as active.
- The tracking plan says `refund` is used in: refunds, net revenue.
- Found by the automated planned-events check.
- The check results do not include a breakdown by day, the date the event was added to the tracking plan, or any count of refunds from a source outside this data.

## Impact
The tracking plan says net revenue depends on `refund`. With no `refund` rows received for the whole period, net revenue from Nov 1, 2020 to Jan 31, 2021 cannot be trusted. If refunds were issued, they are not reflected, and net revenue would show no refunds subtracted. Any refunds reporting for this period will also show nothing, and that may not reflect what actually happened.

Severity is set by the tracking plan as High. That matches the impact here because net revenue is a key business number.

Possible explanations, none of them confirmed by the check results:
- The event may not have been implemented, even though the plan lists it as active.
- Refunds may be sent under a different event name than the one in the plan.
- No refunds may have been issued during this period.

## Suggested next steps
- Confirm with the owner of the tracking plan whether `refund` was implemented and when it was meant to start sending data.
- Check any record of refunds kept outside this data to see whether refunds were issued between Nov 1, 2020 and Jan 31, 2021.
- Check whether refunds are being received under another event name, or as part of another event.
- Identify which net revenue and refunds reports cover this period, and tell their users that refunds are not included until this is resolved.

## Acceptance criteria
- If refunds are issued, a `refund` event is received for each one, and the count can be matched against a record of refunds kept outside this data.
- The status of net revenue and refunds reporting for Nov 1, 2020 to Jan 31, 2021 is settled. Either the missing refunds are added, or the period is clearly marked as not including refunds.
- If the event is not meant to be active, the tracking plan is updated to show that.