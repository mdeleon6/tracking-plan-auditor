# `transaction_id` on purchases arrived as a number instead of a string for 456 of 537 values from Nov 1, 2020 to Nov 12, 2020

**Event:** purchase
**Found by:** · **Date found:**
**Severity:** High

## Description
The tracking plan says the `transaction_id` field on the `purchase` event (in `event_params`) should be a string. An automated data type check found that from Nov 1, 2020 to Nov 12, 2020, 456 of 537 `transaction_id` values (84.9%) arrived as a number.

From Nov 1, 2020 to Nov 10, 2020, no `transaction_id` values arrived as a string. On Nov 11, 2020 and Nov 12, 2020, values arrived as both types. From Nov 13, 2020 to Jan 31, 2021, no values arrived as a number. That stretch includes any days when the field had no values, so it does not show that every purchase on those days had a correctly typed `transaction_id`.

`transaction_id` is used for order counts, for removing duplicate purchases, and for matching orders to the order system.

## Evidence (Nov 1, 2020 to Jan 31, 2021)
- Nov 1, 2020 to Nov 12, 2020: 456 of 537 values (84.9%) arrived as a number.
- Nov 1, 2020 to Nov 10, 2020: no values arrived as a string. The check results do not give separate value counts for these days.
- Nov 11, 2020: 35 of 63 values arrived as a number.
- Nov 12, 2020: 1 of 54 values arrived as a number.
- Nov 13, 2020 to Jan 31, 2021: no values arrived as a number. The check results do not give value counts for these days, or say on which days, if any, the field had no values.
- The check period starts on Nov 1, 2020. The check results do not show whether values also arrived as a number before that date.
- Source: automated field data type check against the tracking plan.

## Impact
This is High because `transaction_id` feeds order counts, and orders are a key business number. Mixed types from Nov 1, 2020 to Nov 12, 2020 could affect:
- **Removing duplicate purchases:** if the deduplication logic compares values strictly, a number and a string with the same digits may not be treated as the same purchase. This is possible but not confirmed.
- **Matching to the order system:** if the order system stores IDs as strings, purchases with a number `transaction_id` may fail to match. This is possible but not confirmed.
- **Loss of characters in the ID:** IDs stored as numbers could lose leading zeros or other characters, which would make them impossible to match. This is possible but not confirmed. The check results do not say whether any values were changed this way.

The check results do not show why the type changed. The switch between Nov 11, 2020 and Nov 12, 2020 could point to a tracking change around that time, but this is unconfirmed.

## Suggested next steps
- Ask the team that owns `purchase` tracking whether a change to how `transaction_id` is sent was released around Nov 11, 2020 to Nov 12, 2020.
- Match the number-typed `transaction_id` values from Nov 1, 2020 to Nov 12, 2020 against the order system. Confirm whether they match after conversion to string, and whether any digits or leading zeros were lost.
- Check how the order count and deduplication logic handle mixed types. Confirm whether purchases from Nov 1, 2020 to Nov 12, 2020 were double-counted or dropped.
- Run the same check on data before Nov 1, 2020 to find out when number values first appeared.
- Confirm whether any days from Nov 13, 2020 to Jan 31, 2021 had no `transaction_id` values. A clean result on those days could otherwise hide missing values.

## Acceptance criteria
- All `transaction_id` values on `purchase` events arrive as a string, as the tracking plan sets.
- The number-typed values from Nov 1, 2020 to Nov 12, 2020 are either converted to strings and confirmed to match the order system, or are flagged so that analyses using that stretch can account for them.
- Order counts and duplicate removal for Nov 1, 2020 to Nov 12, 2020 are checked and give the same result whether `transaction_id` arrived as a number or a string.