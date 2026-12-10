# `view_cart` has no rows from Nov 1, 2020 to Jan 31, 2021

**Event:** view_cart
**Found by:** · **Date found:** · **Severity:** Medium

## Description
The tracking plan lists `view_cart` as an active event, but no `view_cart` rows were received at any point between Nov 1, 2020 and Jan 31, 2021. The automated planned-events check flagged this. That check flags any event that the tracking plan marks as active but that does not appear in the data.

The check results do not show why there are no rows. They also do not show whether customers viewed their carts during this period. Zero rows tells us only that nothing was received for this event. It does not tell us whether the activity happened.

## Evidence (Nov 1, 2020 – Jan 31, 2021)
- Rows received for `view_cart` across the whole period: 0.
- Tracking plan status for `view_cart`: active.
- Tracking plan usage for `view_cart`: checkout funnel.
- Source: automated planned-events check.

## Impact
According to the tracking plan, the checkout funnel uses `view_cart`. With no rows received, any checkout funnel report for this period will have no data at the `view_cart` step. Any step-to-step rates that start or end at `view_cart` cannot be calculated from this data.

The tracking plan sets the severity to Medium, and this ticket keeps that rating. The check results do not say whether overall checkout conversion is calculated through the `view_cart` step. If the overall conversion rate is calculated separately, then only the funnel breakdown is affected, and that matches Medium. If headline conversion numbers do depend on this step, they could not be trusted for this period. In that case the problem would fit High. A next step below asks the plan owner to review the rating.

## Suggested next steps
- Confirm whether `view_cart` was implemented and live at any time between Nov 1, 2020 and Jan 31, 2021.
- Check whether cart views could have been recorded under a different event name. This is only a possible explanation and has not been confirmed.
- Confirm whether the "active" status for `view_cart` in the tracking plan is correct for this period.
- List the checkout funnel reports and metrics that use `view_cart`, and note which of them are used for decisions.
- Ask the tracking plan owner to review the Medium rating, based on whether any headline conversion rate depends on the `view_cart` step.

## Acceptance criteria
- One of the following is true:
  - `view_cart` rows are received in the data, and the planned-events check no longer flags the event.
  - The tracking plan is updated to show that `view_cart` was not active during this period.
- Checkout funnel reports covering Nov 1, 2020 to Jan 31, 2021 note that no `view_cart` data was received for this period.
- The tracking plan owner has confirmed or updated the severity rating.