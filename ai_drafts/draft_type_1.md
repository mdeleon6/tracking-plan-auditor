# 456 of 537 `transaction_id` values on purchases arrived as a number instead of a string, Nov 1 to Nov 12, 2020

**Event:** purchase
**Found by:** · **Date found:** · **Severity:** High

## Description
The tracking plan says `transaction_id` on the `purchase` event (in `event_params`) should always be a string. From Nov 1, 2020 to Nov 12, 2020, 456 of 537 values (84.9%) arrived as a number.

On Nov 11 and Nov 12, 2020, both types arrived on the same day. According to the check results, no wrong-type values arrived on any other day in the checked period (Nov 1, 2020 to Jan 31, 2021). The check results do not say what caused the change in type.

`transaction_id` is used for order counts, for removing duplicate purchases, and for matching orders to the order system.

## Evidence (Nov 1, 2020 – Jan 31, 2021)
- Check: field data type. A field is flagged when any value arrives as a different type than the tracking plan sets.
- Nov 1 to Nov 12, 2020: 456 of 537 `transaction_id` values (84.9%) arrived as a number.
- Nov 11, 2020: 35 of 63 values arrived as a number. Both types arrived on this day.
- Nov 12, 2020: 1 of 54 values arrived as a number. Both types arrived on this day.
- Nov 1 to Nov 10, 2020: The check results do not list these as days when both types arrived. They do not give counts for each of these days.
- Nov 13, 2020 to Jan 31, 2021: The check results report no wrong-type values. They do not give value counts for this range. The check only shows which types were received. It does not show whether all purchases were received or whether the string values are correct.
- Missing from the check results:
  - The number of purchase events without any `transaction_id`.
  - The total number of values for the full period.

## Impact
This is **High** because `transaction_id` feeds order counts, duplicate removal, and matching to the order system. Order counts are a key business number. Until the number-type values are reviewed, order numbers for Nov 1 to Nov 12, 2020 cannot be trusted.

The following risks are possible and unconfirmed. The check results do not show whether any of them happened:
- **Duplicate removal:** Duplicate removal may fail if the same ID arrived once as a number and once as a string. This could happen on Nov 11 and Nov 12, when both types arrived. Duplicates would then be counted as separate orders.
- **Matching to the order system:** Matching may fail or skip rows where the type does not match what the order system stores.
- **Changed IDs:** Storing an ID as a number can change it, for example by dropping leading zeros or losing digits on long IDs. A changed ID would no longer match its order.

## Suggested next steps
- Get per-day value counts for Nov 1 to Nov 10, 2020. These would confirm whether every value on those days arrived as a number.
- Compare number-type `transaction_id` values from Nov 1 to Nov 12, 2020 with order system IDs. Check whether each one still matches exactly, with no leading zeros dropped and no digits lost.
- On Nov 11 and Nov 12, 2020, check whether any `transaction_id` appears both as a number and as a string. If it does, check whether those purchases were counted twice.
- Ask whoever owns tracking for the `purchase` event what changed around Nov 11 to Nov 12, 2020, when number values stopped arriving.
- Re-run order counts and order system matching for Nov 1 to Nov 12, 2020, with all `transaction_id` values handled as strings.

## Acceptance criteria
- All `transaction_id` values on `purchase` events arrive as a string, as the tracking plan sets.
- Number-type values from Nov 1 to Nov 12, 2020 are either converted to strings that exactly match order system IDs or marked as unmatched, with the unmatched count recorded.
- Order counts and duplicate removal for Nov 1 to Nov 12, 2020 are rechecked against the order system after the values are handled as strings.