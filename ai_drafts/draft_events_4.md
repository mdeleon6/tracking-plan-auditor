# `view_cart` has 0 rows from Nov 1, 2020 to Jan 31, 2021, though the tracking plan lists it as active

**Event:** view_cart
**Found by:** · **Date found:** · **Severity:** Medium

## Description
The tracking plan lists `view_cart` as an active event, but the data has no rows for it from Nov 1, 2020 to Jan 31, 2021. The automated "planned events" check flags any event that the plan marks as active but that never appears in the data. According to the tracking plan, `view_cart` is used in the checkout funnel.

The check results only show what was received. They do not show whether people viewed their carts during this period or whether the event was sent and then lost.

## Evidence (Nov 1, 2020 to Jan 31, 2021)
- Check: planned events. It flags events that the tracking plan lists as active but that never appear in the data.
- `view_cart` rows received in the whole period: 0.
- Tracking plan status for `view_cart`: active.
- Tracking plan usage for `view_cart`: checkout funnel.
- Not in the check results:
  - The date the tracking plan expected `view_cart` to start being sent.
  - Whether other checkout funnel events arrived in this period.
  - Any data from before Nov 1, 2020 or after Jan 31, 2021.

## Impact
Any checkout funnel step that uses `view_cart` will show nothing for this period. Drop-off and step-to-step conversion involving the cart view cannot be measured from this data.

The severity is Medium because the tracking plan sets it at Medium. The check results do not show whether any key business number depends on `view_cart`, such as an overall checkout conversion rate. If one does, the problem would meet the High definition, because a key business number could not be trusted. A next step below asks the plan owner to review the rating.

Possible causes include the event never being implemented, being sent under a different name, or being dropped before reaching the data. None of these are confirmed by the check results.

## Suggested next steps
- Confirm whether `view_cart` was ever implemented and when it was expected to start sending data.
- Check whether cart views are being recorded under a different event name. If so, either update the tracking plan or correct the event name.
- Find out which checkout funnel reports or metrics use `view_cart`, and whether any of them feed a key business number such as a conversion rate.
- Ask the tracking plan owner to review the Medium rating. If a key conversion rate relies on `view_cart`, the rating may need to be High.
- Find out whether `view_cart` data exists outside Nov 1, 2020 to Jan 31, 2021. The check results do not cover other periods.

## Acceptance criteria
- `view_cart` rows are received in the data whenever a user views their cart, and the planned events check no longer flags it.
- The tracking plan matches what is actually sent. Either `view_cart` arrives under the name in the plan, or the plan is updated to show the correct name or status.
- Any checkout funnel analysis that covers Nov 1, 2020 to Jan 31, 2021 notes that no `view_cart` rows were received in that period.