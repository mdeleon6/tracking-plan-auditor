# select_item fired 31007 times but its required event view_item_list fired 22 times on 70 days from Nov 23, 2020 to Jan 31, 2021

**Event:** select_item (requires view_item_list)
**Found by:** · **Date found:**
**Severity:** Medium

## Description
In the tracking plan, `select_item` depends on `view_item_list`. A user can only select an item from a list that was shown, so `view_item_list` should be recorded at least as often as `select_item`.

The automated event dependencies check flags a day when `select_item` fires more often than `view_item_list` by more than chance allows. It uses a binomial test, corrected for the number of days checked. The check covered every day with data from Nov 1, 2020 to Jan 31, 2021. It flagged 70 days, with the first on Nov 23, 2020 and the last on Jan 31, 2021. Days not flagged had no break.

On the flagged days, `select_item` was recorded 31007 times and `view_item_list` 22 times. The check results do not explain why. They also cannot tell whether the list views did not happen or happened but were not received.

## Evidence (Nov 1, 2020 to Jan 31, 2021)
- Flagged days: 70, from Nov 23, 2020 to Jan 31, 2021. The check results do not list each flagged day, so it is not known whether every day in that stretch was flagged.
- On the flagged days, `select_item` fired 31007 times and `view_item_list` fired 22 times.
- On the flagged days, `select_item` fired 1409.4 times as often as `view_item_list`.
- Over the whole data period, `select_item` fired 31007 times and `view_item_list` fired 71 times. This is the same `select_item` count as on the flagged days. Only 22 of the 71 `view_item_list` events fell on flagged days.
- Daily counts for either event are not in the check results.
- Source: automated event dependencies check (binomial test, corrected for the number of days checked).

## Impact
The tracking plan lists these uses for the two events:
- **`select_item`:** product list click-through rate and item selection reporting.
- **`view_item_list`:** product list views and the list-to-product funnel step.

On the flagged days, product list views will be far lower than the item selections that depend on them. Any product list click-through rate or list-to-product funnel step that compares these two events will not be meaningful on those days. This also applies to any comparison of those days with days that were not flagged.

The `select_item` count alone should not be treated as complete or correct either. The check only shows that the two events disagree. It does not show which one is wrong.

Severity is Medium. Product list reporting and one funnel step are affected. According to the tracking plan, neither event feeds revenue, orders, units sold or an overall conversion rate. If the list-to-product funnel step does feed an overall conversion rate, this rating should be reconsidered.

## Suggested next steps
- Get the daily counts of `select_item` and `view_item_list` from Nov 1, 2020 to Jan 31, 2021, plus the full list of flagged days. These are needed to see exactly when the two events stopped matching.
- Confirm on which pages or list types `view_item_list` is meant to fire. Then check whether it is being sent on each of them. One possible, unconfirmed explanation is that `view_item_list` stopped being sent on some or all lists.
- Check whether `select_item` fires from places that do not show a list, or fires more than once per selection. This is another possible, unconfirmed explanation.
- Ask the tracking plan owner whether the list-to-product funnel step feeds any overall conversion rate, so the severity can be confirmed.
- Tell owners of product list click-through and list-to-product funnel reporting that the flagged days are affected.

## Acceptance criteria
- After a fix, the event dependencies check flags no days where `select_item` fires more often than `view_item_list`.
- The cause of the mismatch is identified and written down. Any affected reports clearly mark the days from Nov 23, 2020 to Jan 31, 2021 as unreliable for `select_item` and `view_item_list` comparisons, unless the data is corrected.