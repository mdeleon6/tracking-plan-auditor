# `add_to_wishlist` has no rows from Nov 1, 2020 to Jan 31, 2021, though the tracking plan lists it as active

**Event:** add_to_wishlist
**Found by:** · **Date found:** · **Severity:** Medium

## Description
The tracking plan lists `add_to_wishlist` as an active event, but no rows for it were received at any point between Nov 1, 2020 and Jan 31, 2021. The automated planned-events check flagged it. That check flags any event the tracking plan lists as active that never appears in the data.

The check results show only what was received. They do not show whether users added items to a wishlist during this period. The cause has not been confirmed. Possible explanations include:
- The event was never set up.
- The event is sent under a different name.
- The wishlist feature was not available to users.
- There was no wishlist activity.

None of these has been checked.

## Evidence (Nov 1, 2020 – Jan 31, 2021)
- Check: planned events (flags events the tracking plan lists as active that never appear in the data).
- Rows received for `add_to_wishlist` in the whole period: 0.
- Tracking plan status for `add_to_wishlist`: active.
- The check results do not include:
  - the date `add_to_wishlist` was expected to start sending
  - any expected volume
  - whether the event was ever received before Nov 1, 2020

## Impact
According to the tracking plan, `add_to_wishlist` is used in wishlist reporting. Wishlist reporting has no `add_to_wishlist` data for Nov 1, 2020 to Jan 31, 2021. Any figures it shows for this period based on this event will be empty and should not be read as zero wishlist activity.

The severity is Medium because the tracking plan sets it. That rating also fits these rules: the event is used for wishlist reporting, which is a secondary report. The tracking plan does not list any key business number that depends on it, such as revenue, orders, units sold or conversion rates.

## Suggested next steps
- Ask the tracking plan owner whether `add_to_wishlist` was meant to be sent during Nov 1, 2020 – Jan 31, 2021, and from what date.
- Confirm whether a wishlist feature was available to users during this period.
- Check whether wishlist actions are being recorded under a different event name than the one in the tracking plan.
- Let the users of wishlist reporting know this period has no `add_to_wishlist` data, and find out whether any figures have been shared from it.

## Acceptance criteria
- If the event should be active: a test wishlist action produces an `add_to_wishlist` row, and rows keep arriving in later data.
- If the event is not meant to be active: the tracking plan is updated to show its real status, so the planned-events check no longer flags it.
- Wishlist reporting clearly notes that no `add_to_wishlist` data was received for Nov 1, 2020 – Jan 31, 2021.