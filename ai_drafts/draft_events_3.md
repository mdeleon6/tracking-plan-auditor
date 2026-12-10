# `remove_from_cart` has no rows in the data from Nov 1, 2020 to Jan 31, 2021

**Event:** remove_from_cart
**Found by:** · **Date found:**
**Severity:** Low

## Description
The tracking plan lists `remove_from_cart` as an active event, but no rows for it were received at any point between Nov 1, 2020 and Jan 31, 2021. The automated planned-events check flagged it. That check flags any event the tracking plan marks as active that never appears in the data.

The check results do not say whether customers removed items from their carts during this period. They only show that no `remove_from_cart` rows were received. The cause is not confirmed. Possible explanations, none of them confirmed, include:
- The event was never implemented.
- The event is sent under a different name.
- The event is being dropped before it reaches the data.

## Evidence (Nov 1, 2020 – Jan 31, 2021)
- Check: planned events.
- The tracking plan status for `remove_from_cart` is active.
- 0 rows were received for `remove_from_cart` in the whole period.
- The tracking plan says the event is used in cart removal reporting.
- The check results do not include any of the following:
  - whether the event appeared in data before Nov 1, 2020 or after Jan 31, 2021
  - when the event was expected to start sending
  - any query or code reference

## Impact
Cart removal reporting has no data from this event for the whole period. Any report built on it for Nov 1, 2020 to Jan 31, 2021 will show nothing. That empty result cannot be read as "no items were removed from carts."

The tracking plan lists cart removal reporting as the only use of this event. The check results do not show any key business number that depends on it, such as revenue, orders, units sold or conversion rates.

The tracking plan sets the severity to Low, so this ticket uses Low. However, the event has no rows across the entire period, not just a few events on one day. If anyone uses cart removal reporting to make decisions, Medium may be a better fit, because a secondary type of reporting would have no data at all. A next step below asks the plan owner to review the rating.

## Suggested next steps
- Confirm whether `remove_from_cart` was ever implemented. If it was, find out when it was expected to start sending data.
- Check whether cart removals are being recorded under a different event name or as part of another event.
- If the event is implemented and should be sending, trace where it is lost between the site or app and the data.
- Find out who uses cart removal reporting, and whether any decisions currently rely on it.
- Ask the tracking plan owner to review the Low severity rating, given that the event has no rows for the full period.
- If the event is not meant to be active, update the tracking plan so it is no longer listed as active.

## Acceptance criteria
- One of these is true:
  - `remove_from_cart` rows are received when cart removals happen, and the planned-events check no longer flags the event.
  - The tracking plan is updated to show the event as not active.
- Cart removal reporting for Nov 1, 2020 to Jan 31, 2021 is clearly marked as having no `remove_from_cart` data for that period, unless the missing data is recovered.
- The tracking plan owner has confirmed or changed the severity rating.