# `remove_from_cart` has 0 rows from Nov 1, 2020 to Jan 31, 2021, though the tracking plan lists it as active

**Event:** remove_from_cart
**Found by:**
**Date found:**
**Severity:** Low

## Description
The tracking plan lists `remove_from_cart` as an active event, but the check results show 0 rows of it from Nov 1, 2020 to Jan 31, 2021. An automated check flagged this. The check compares the events marked active in the tracking plan with the events that appear in the data.

The check results only show what was received. They do not show whether customers removed items from their carts during this period. They also do not show whether the event was never set up, was set up but not sent, or was sent but not received. The cause is not known.

## Evidence (Nov 1, 2020 to Jan 31, 2021)
- Check: planned events. It flags an event when the tracking plan lists it as active and it never appears in the data.
- Rows received for `remove_from_cart` from Nov 1, 2020 to Jan 31, 2021: 0.
- The tracking plan marks the event as active.
- The tracking plan says the event is used in cart removal reporting.
- The check results do not include daily counts, so there is nothing showing whether the event was ever received before Nov 1, 2020 or after Jan 31, 2021.

## Impact
Cart removal reporting has no `remove_from_cart` data for any day from Nov 1, 2020 to Jan 31, 2021. Any cart removal figures for this period will show zero or will be blank. That result reflects what was received, and it may not reflect what customers actually did.

The tracking plan sets the severity to Low, so this ticket uses Low. The tracking plan does not list any key business number, such as revenue, orders, units sold or conversion rates, as depending on this event. However, the check results do not say whether anyone acts on cart removal reporting. If people do use it, this whole report is empty for the period, which may justify a higher rating. A next step below asks for that review.

## Suggested next steps
- Confirm with the owners of the tracking setup whether `remove_from_cart` was ever set up to send, and whether it was meant to be live from Nov 1, 2020 to Jan 31, 2021.
- Find out whether `remove_from_cart` appears in the data at any time outside Nov 1, 2020 to Jan 31, 2021. This is not covered by the check results.
- Confirm with the owners of cart removal reporting whether anyone uses that report for decisions, and whether it currently shows empty or zero values for this period.
- Ask the tracking plan owner to review the Low rating, given that cart removal reporting has no data for the full period.
- If the event is not meant to be sent, update the tracking plan so it is no longer listed as active.

## Acceptance criteria
- Either `remove_from_cart` rows are received in the data while the tracking plan lists the event as active, or the tracking plan is updated so the event is no longer listed as active.
- The owners of cart removal reporting know that no `remove_from_cart` rows were received from Nov 1, 2020 to Jan 31, 2021, and figures for that period are marked as having no data, not as zero removals.
- The tracking plan owner has confirmed or changed the severity rating.