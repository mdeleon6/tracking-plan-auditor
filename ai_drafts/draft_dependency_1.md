# select_item fired 1409.4 times as often as view_item_list on 70 days from Nov 23, 2020 to Jan 31, 2021

**Event:** select_item (requires view_item_list)
**Found by:** · **Date found:** · **Severity:** Medium

## Description
`select_item` records a person selecting an item from a product list. `view_item_list` records a product list being shown. According to the tracking plan, `select_item` depends on `view_item_list`, because an item can only be selected from a list that was shown. On any given day, `select_item` should not fire more often than `view_item_list`.

An automated event-dependency check covered every day from Nov 1, 2020 to Jan 31, 2021. It flagged 70 days, from Nov 23, 2020 to Jan 31, 2021, where `select_item` fired more often than `view_item_list`. Across those days, `select_item` fired 31007 times and `view_item_list` fired 22 times.

The check results do not show which event is wrong. `view_item_list` could be under-recorded, `select_item` could be over-recorded, or both could be affected. Neither cause has been confirmed.

## Evidence (Nov 1, 2020 – Jan 31, 2021)
- **Check:** Event dependencies. A day is flagged when an event fires more often than the event it requires.
- **Period checked:** Nov 1, 2020 to Jan 31, 2021. Every day was checked. Days not listed in the check results had no break.
- **Days flagged:** 70, from Nov 23, 2020 to Jan 31, 2021.
- **Event counts on flagged days:** `select_item` fired 31007 times and `view_item_list` fired 22 times.
- **Ratio on flagged days:** `select_item` fired 1409.4 times as often as `view_item_list`.
- **Usage according to the tracking plan:**
  - `select_item`: product list click-through rate and item selection reporting.
  - `view_item_list`: product list views and the list-to-product funnel step.
- **Missing from the check results:**
  - Daily counts for either event.
  - Counts for days that were not flagged, including Nov 1–22, 2020.
  - The normal ratio between the two events before the break.

## Impact
The following uses are unreliable for the flagged days:
- **Product list click-through rate.** This depends on both events, and they do not agree.
- **Product list views.** These may be undercounted if `view_item_list` is not being fully recorded.
- **The list-to-product funnel step.** This also depends on both events.
- **Item selection reporting.** This may be overstated if `select_item` is firing when it should not.

Comparing these numbers across Nov 23, 2020 would also be misleading, because the days before that date were not flagged.

**Severity reason:** Medium. Based on the tracking plan uses listed in the check results, the affected metrics are secondary list and funnel metrics. Revenue, orders, units sold and overall conversion rates are not listed as depending on these events. However, the check results do not say whether the list-to-product funnel step feeds into an overall conversion rate. If it does, the severity should be reconsidered.

## Suggested next steps
- **Find the start of the break.** Pull daily counts of `select_item` and `view_item_list` for the full period, including Nov 1–22, 2020. This will establish the normal relationship between the two events and show whether the change starts on Nov 23, 2020.
- **Check which event is wrong.** Determine whether `view_item_list` is still being sent wherever product lists are shown.
- **Check where `select_item` fires.** Determine whether `select_item` is firing in places where no product list is shown, or more than once per selection.
- **Confirm the funnel's use.** Ask the tracking plan owner whether the list-to-product funnel step is used in any overall conversion rate. If it is, raise the severity.
- **Warn report users.** Tell users of product list click-through rate and list-to-product funnel reporting that data from Nov 23, 2020 to Jan 31, 2021 is unreliable until this is resolved.

## Acceptance criteria
- The event-dependency check flags no days for `select_item` against `view_item_list`.
- The cause is identified, and the team knows which of the two events was recorded incorrectly.
- Reports using these events either exclude or clearly mark Nov 23, 2020 to Jan 31, 2021. This applies until the data for that period is corrected or confirmed as unrecoverable.