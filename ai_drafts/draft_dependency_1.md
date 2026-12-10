# select_item fired 1409.4 times as often as view_item_list on 70 flagged days, Nov 23, 2020 to Jan 31, 2021

**Event:** select_item (requires view_item_list)
**Found by:** · **Date found:** · **Severity:** Medium

## Description
`select_item` records a user selecting an item from a product list. According to the tracking plan, it requires `view_item_list`, because an item can only be selected from a list that was shown. On any day, `select_item` should therefore not fire far more often than `view_item_list`.

An automated event dependency check flagged 70 days, from Nov 23, 2020 to Jan 31, 2021. On those days `select_item` fired 31007 times and `view_item_list` fired only 22 times. `select_item` fired 1409.4 times as often as `view_item_list`.

The check results do not show why this happened. One or both events may be recorded incorrectly. The check results do not say which.

## Evidence (Nov 1, 2020 – Jan 31, 2021)
- **How the check works:** A day is flagged when `select_item` fires more often than `view_item_list` by more than chance allows, given how the two events compare over the whole period. The check uses a binomial test, corrected for the number of days checked.
- **Days checked:** Every day with data in the period was checked. Days not listed had no break. The check results do not say which days had data.
- **Days flagged:** 70, from Nov 23, 2020 to Jan 31, 2021. The check results list the first and last flagged day but not each flagged day.
- **On the flagged days:**
  - `select_item` fired 31007 times.
  - `view_item_list` fired 22 times.
  - `select_item` fired 1409.4 times as often as `view_item_list`.
- **Over the whole period:**
  - `select_item` fired 31007 times. This is the same count as on the flagged days alone.
  - `view_item_list` fired 71 times.
- **Not in the check results:**
  - Counts for each event on days that were not flagged.
  - Daily counts for either event.
  - The ratio between the two events over the whole period.

## Impact
According to the tracking plan, these events are used in:
- `select_item`: product list click-through rate and item selection reporting.
- `view_item_list`: product list views and the list-to-product funnel step.

Until the cause is known, these numbers cannot be trusted for the flagged days or for any period that includes them:
- Product list click-through rate.
- Product list views.
- The list-to-product funnel step.

The check results do not show whether the problem is in `select_item`, `view_item_list` or both.

The severity is Medium because the affected metrics are product list and funnel step reporting. Based on the tracking plan uses in the check results, no key business number depends on these two events, such as revenue, orders, units sold or overall conversion rate. If any of these events feeds an overall conversion rate or another key business number, the severity should be raised to High.

## Suggested next steps
- Confirm whether `view_item_list` was meant to be sent from Nov 23, 2020 to Jan 31, 2021. If it was, find out why so few were received. A possible, unconfirmed explanation is that `view_item_list` stopped being sent or was not implemented on some list pages.
- Check whether `select_item` could be firing more than once per selection, or firing from places that do not send `view_item_list`. These are possible, unconfirmed explanations.
- Get daily counts of both events for the whole period, including days that were not flagged, to see how the two events compared before Nov 23, 2020 and on unflagged days.
- Confirm with the owners of product list click-through rate, product list views and the list-to-product funnel step whether any key business number depends on these events, so the severity can be reviewed.

## Acceptance criteria
- The dependency check, rerun over the same period after a fix or data correction, flags no days where `select_item` fires more often than `view_item_list` beyond what chance allows.
- Every `select_item` comes from a product list that also sends `view_item_list`, as the tracking plan requires.
- Until the problem is resolved, any report on product list click-through rate, product list views or the list-to-product funnel step that covers Nov 23, 2020 to Jan 31, 2021 notes that these days were flagged.