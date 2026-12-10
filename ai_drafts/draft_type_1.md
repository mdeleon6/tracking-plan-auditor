# 84.9% of `transaction_id` values on purchase events arrived as a number instead of a string from Nov 1, 2020 to Nov 12, 2020

**Event:** purchase
**Found by:** · **Date found:** · **Severity:** High

## Description
The tracking plan sets the `transaction_id` field (in `event_params`) on the `purchase` event to the string type. From Nov 1, 2020 to Nov 12, 2020, 456 of 537 `transaction_id` values (84.9%) arrived as a number instead.

From Nov 1, 2020 to Nov 10, 2020, no `transaction_id` values arrived as a string. On Nov 11, 2020 and Nov 12, 2020, values arrived as both types. From Nov 13, 2020 to Jan 31, 2021, no values of the wrong type were found.

`transaction_id` is used for order counts, for removing duplicate purchases, and for matching orders to the order system.

## Evidence (Nov 1, 2020 – Jan 31, 2021)
- Check run: field data type. A field is flagged when any value arrives as a different type than the tracking plan sets.
- Field: `transaction_id`. Location: `event_params`. Type set by the tracking plan: string. Wrong type received: number.
- Nov 1, 2020 to Nov 12, 2020: 456 of 537 values (84.9%) arrived as a number.
- Nov 1, 2020 to Nov 10, 2020: no values arrived as a string. The check results do not give daily counts for these days.
- Nov 11, 2020: values arrived as both types, with 35 of 63 as a number.
- Nov 12, 2020: values arrived as both types, with 1 of 54 as a number.
- Nov 13, 2020 to Jan 31, 2021: no values of the wrong type. The check results say this range may include days when the field had no values at all. They do not say which days, if any, those were.
- The check results only cover the type of each value. They do not show whether the number values match the IDs held in the order system. They also do not show whether any part of an ID was changed or lost when it was sent as a number.

## Impact
`transaction_id` is used to count orders, remove duplicate purchases and match orders to the order system. Order counts are a key business number. For Nov 1, 2020 to Nov 12, 2020, these uses may be affected in the following ways:

- **Matching to the order system:** IDs sent as numbers may not match the string IDs in the order system. Any purchases that fail to match would be left out of order matching for those days.
- **Removing duplicates:** On Nov 11, 2020 and Nov 12, 2020, both types arrived. If the same purchase was sent once as a number and once as a string, the two copies might not be recognised as duplicates. That could cause the purchase to be counted twice.
- **Possible changes to the ID itself (unconfirmed):** When an ID is stored as a number, some characters can be changed or dropped, such as leading zeros. The check results do not show whether this happened here.

The severity is High because order counts depend on this field, so they cannot be trusted for Nov 1, 2020 to Nov 12, 2020 until the effect is checked.

The check results do not show that data from Nov 13, 2020 onward is complete or correct. They only show that no values of the wrong type were found in that range.

## Suggested next steps
- Find out whether a change to how `transaction_id` is sent was made on or around Nov 11, 2020 and Nov 12, 2020, when both types arrived. This is a possible explanation and has not been confirmed.
- Take a sample of the number values from Nov 1, 2020 to Nov 12, 2020 and compare them with the matching orders in the order system. This will show whether the IDs are intact and whether they match once converted to a string.
- For Nov 11, 2020 and Nov 12, 2020, check whether any purchase appears with the same ID in both types. This would show whether duplicate removal missed any purchases.
- Confirm whether the analyses and reports that use order counts for Nov 1, 2020 to Nov 12, 2020 convert `transaction_id` to a string before counting, removing duplicates or matching.
- Find out which days, if any, from Nov 13, 2020 to Jan 31, 2021 had no `transaction_id` values.

## Acceptance criteria
- All `transaction_id` values on `purchase` events arrive as a string, as set by the tracking plan.
- For Nov 1, 2020 to Nov 12, 2020, one of the following is true:
  - the number values are confirmed to match the order system once converted to a string, or
  - the affected purchases are clearly identified so analyses can handle them.
- Duplicate removal for Nov 11, 2020 and Nov 12, 2020 is confirmed to treat an ID the same way whether it arrived as a number or a string.