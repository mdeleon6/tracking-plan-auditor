# `select_item` fired more often than `view_item_list` on 70 days from Nov 23, 2020 to Jan 31, 2021

**Event:** select_item (requires view_item_list)
**Found by:** · **Date found:** · **Severity:** Medium

## Description
An item can only be selected from a list that was shown. So `select_item` should not fire much more often than `view_item_list`. On 70 days between Nov 23, 2020 and Jan 31, 2021, `select_item` fired far more often than `view_item_list`, by more than chance allows.

On the flagged days, `select_item` fired 31007 times, while `view_item_list` fired only 22 times.

The check results do not show which event is wrong. Either `view_item_list` is being under-received, or `select_item` is being over-received, or both. The cause is not confirmed.

## Evidence (Nov 1, 2020 – Jan 31, 2021)
- **Check:** event dependencies. A day is flagged when an event fires more often that day than the event it requires, by more than chance allows, given how the two events usually compare. The check uses a binomial test, corrected for the number of days checked.
- **Days checked:** every day in the period. Days not listed had no break.
- **Days flagged:** 70, from Nov 23, 2020 to Jan 31, 2021.
- **On the flagged days:**
  - `select_item` fired 31007 times.
  - `view_item_list` fired 22 times.
  - `select_item` fired 1409.4 times as often as `view_item_list`.
- **Across the whole period:**
  - `select_item` fired 31007 times. This is the same figure as on the flagged days.
  - `view_item_list` fired 71 times.
- **Missing from the check results:**
  - Daily counts for each event.
  - The list of individual flagged dates.
  - The usual ratio between the two events that the test compares against.

## Impact
According to the tracking plan, these two events feed the following reporting:
- `select_item`: product list click-through rate and item selection reporting.
- `view_item_list`: product list views and the list-to-product funnel step.

With the counts above, none of these can be trusted for the flagged days:
- Product list click-through rate would compare 31007 selections against 22 list views.
- Product list views and the list-to-product funnel step cannot be relied on, because we do not know whether the `view_item_list` count is complete.

Severity is **Medium** for two reasons:
- The affected metrics are product list and item selection reporting and one funnel step.
- According to the tracking plan, no key business number depends on these events. That includes revenue, orders, units sold and overall conversion rate.

If it turns out that a key number such as overall conversion is built from either event, the severity should be raised to High.

## Suggested next steps
- **Find out which event is wrong.** Check whether `view_item_list` is being sent whenever a product list is shown, and whether `select_item` fires only when an item is selected from a list.
- **Get the missing detail.** Request daily counts of both events for the whole period, so the start of the break can be pinned down. The check results only say that flagged days run from Nov 23, 2020.
- **Look into possible, unconfirmed causes:**
  - `view_item_list` is not being sent on some lists or pages.
  - `select_item` is being sent from places that do not show a list.
  - `select_item` is firing more than once per selection.
- **Review dependent reporting.** Find any report or dashboard that uses product list click-through rate, product list views or the list-to-product funnel step for Nov 23, 2020 to Jan 31, 2021, and mark it as unreliable for that period.

## Acceptance criteria
- Rerunning the event dependency check over the same period, or over new data after a fix, flags no days for `select_item` against `view_item_list`.
- The cause is identified and written on this ticket, including which event was wrong.
- Reporting that uses these events either excludes the flagged days or is corrected once the affected data is fixed.