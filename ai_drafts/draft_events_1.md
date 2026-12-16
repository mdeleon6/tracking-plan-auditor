# No `add_to_wishlist` events received from Nov 1, 2020 to Jan 31, 2021

**Event:** add_to_wishlist
**Found by:**
**Date found:**
**Severity:** Medium

## Description
The tracking plan lists `add_to_wishlist` as an active event, but no rows for it were received at any point from Nov 1, 2020 to Jan 31, 2021. The automated planned-events check flagged it. That check flags any event the tracking plan marks as active that never appears in the data.

Zero rows tells us only that nothing was received. It does not tell us whether wishlist adds happened during this period. The check results do not give a cause.

## Evidence (Nov 1, 2020 to Jan 31, 2021)
- Rows received for `add_to_wishlist` across the whole period: 0.
- Status in the tracking plan: active.
- Severity in the tracking plan: Medium.
- Use listed in the tracking plan: wishlist reporting.
- The check results do not include:
  - any data from before Nov 1, 2020 or after Jan 31, 2021
  - when `add_to_wishlist` was added to the tracking plan
  - whether a wishlist feature was available to users during this period

## Impact
Wishlist reporting has no `add_to_wishlist` data for Nov 1, 2020 to Jan 31, 2021. Any wishlist numbers for this period would show nothing. That is not a confirmed measurement of zero activity.

The severity is Medium, as set by the tracking plan. That rating fits this problem. Wishlist reporting is the only use the tracking plan lists for this event, and the check results do not show any key business number depending on it, such as revenue, orders, units sold or conversion rates.

## Suggested next steps
- Confirm with the owner of the tracking plan whether `add_to_wishlist` was expected to be sent from Nov 1, 2020 to Jan 31, 2021. If it was not, the plan's "active" status may be out of date. This is a possible explanation only and has not been confirmed.
- Confirm whether a wishlist feature was available to users during this period.
- If the event was expected, check whether it is implemented and being sent. This should include checking whether it is being sent under a different name than the one in the tracking plan. These are possibilities only and have not been confirmed.
- Ask the people who use wishlist reporting whether they have been relying on figures for this period. Tell them the figures are empty.

## Acceptance criteria
One of the following is true:
- `add_to_wishlist` rows are received whenever users add items to a wishlist, and the planned-events check no longer flags the event.
- The tracking plan is updated to show that `add_to_wishlist` is not active, and wishlist reporting notes that no data exists for Nov 1, 2020 to Jan 31, 2021.