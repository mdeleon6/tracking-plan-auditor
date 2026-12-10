# 7.9% of purchases are missing `transaction_id`, `value`, `purchase_revenue`, `tax` and `payment_type` from Nov 1, 2020 to Jan 31, 2021

**Event:** purchase
**Found by:** · **Date found:** · **Severity:** High

## Description
An automated required field coverage check flags a field when it is present on fewer than 99% of events. Five fields on the `purchase` event are flagged: `transaction_id`, `value`, `purchase_revenue`, `tax` and `payment_type`. Each is present on 92.1% of purchase events and missing on 7.9%. That leaves each field 6.9 percentage points short of the 99% threshold.

The five fields are not missing at random. Each one is missing on 450 records, and every pair of these fields is missing together on 450 records. This means the same 450 purchase events are missing all five fields at once. These same 450 records are also missing `shipping_tier`.

Most of the missing records are concentrated in two periods:
- **Dec 30, 2020.** Coverage dropped on this day and was back to normal on the next day with data.
- **Jan 26, 2021 onward.** Coverage dropped and stayed low through the end of the data period.

The cause is not known.

## Evidence (Nov 1, 2020 – Jan 31, 2021)

**Overall coverage**
- Each of `transaction_id`, `value`, `purchase_revenue`, `tax` and `payment_type` has 92.1% coverage, measured per event.
- Each field is missing on 450 records.
- The total number of purchase events in the period is not included in the check results.

**Fields missing together**
- Every pair of the five flagged fields is missing together on 450 records. About 36 would be expected if the fields went missing independently.
- Each of the five flagged fields is missing together with `shipping_tier` on 450 records. About 121 would be expected if they went missing independently.
- `shipping_tier` is missing on 1533 records. It is not one of the fields flagged in these check results, and its coverage percentage is not given.

**Days far below typical coverage**
- The five fields have a typical daily coverage of 96.3%.
- The check flagged days where coverage was more than 10 points below that typical level and the drop was too large to be chance:
  - Dec 30, 2020: 22 of 37 had the fields (59.5%).
  - Jan 26, 2021 to Jan 31, 2021: 50 of 282 had the fields (17.7%).
- 247 of the 450 missing records fall on these days. The check results do not break down the other missing records by day.

**Days far below the previous 7 days**
The check also compared each day with the previous 7 days with data, combined. The results below are identical for all five fields.

| Date | Had the fields | Coverage | Previous 7 days combined | Next day with data |
|---|---|---|---|---|
| Dec 30, 2020 | 22 of 37 | 59.5% | 98.0% | 100.0% (back within 10 points) |
| Jan 26, 2021 | 22 of 55 | 40.0% | 91.5% | 22.2% (still more than 10 points below) |
| Jan 27, 2021 | 12 of 54 | 22.2% | 85.1% | 7.2% (still more than 10 points below) |
| Jan 28, 2021 | 5 of 69 | 7.2% | 76.1% | 11.1% (still more than 10 points below) |
| Jan 29, 2021 | 6 of 54 | 11.1% | 62.2% | 16.1% (still more than 10 points below) |

- The "previous 7 days combined" figure falls from Jan 26, 2021 to Jan 29, 2021 because it includes the low days that came before.
- The check notes that once a lower level becomes normal, later days are no longer flagged. The absence of individual flags after Jan 29, 2021 therefore does not mean coverage recovered.
- The individual-day results in the check results end at Jan 29, 2021. Results for any later days in the period are missing, and the check results do not give the date of the "next day with data" in any row.

**Source**
- Automated required field coverage check, with a 99% threshold, a binomial test for daily drops, and correction for the number of days and fields checked.

## Impact
These five fields feed key business numbers:

| Field | Used in |
|---|---|
| `transaction_id` | Order counts, removing duplicate purchases, matching orders to the order system |
| `value` | Revenue, average order value |
| `purchase_revenue` | Revenue, average order value |
| `tax` | Revenue before and after tax |
| `payment_type` | Orders and revenue by payment type |

The 450 affected records carry no `value`, `purchase_revenue` or `tax`, so they cannot contribute to revenue figures. With no `transaction_id`, they also cannot be:
- deduplicated,
- counted in order counts that rely on `transaction_id`, or
- matched to the order system.

It is not known whether these records are real, unique purchases or duplicates. Either way, revenue, order counts and average order value for this period cannot be trusted as reported. The Jan 26, 2021 to Jan 31, 2021 data is the most affected, and the check results do not show whether the problem continued after Jan 31, 2021.

Because revenue, order counts and average order value all depend on these fields, this is **High** severity.

The five fields are always missing together, which might point to one shared source, such as a single part of the purchase tracking that failed on these records. This is possible and unconfirmed. Fields missing at the same time do not prove a shared cause.

## Suggested next steps
- **Compare with the order system.** Compare order counts and revenue from the order system with tracked purchases for Dec 30, 2020 and for Jan 26, 2021 to Jan 31, 2021. This should show whether the affected records are real orders.
- **Check for changes on the affected dates.** Find out whether any change to the purchase tracking, the site or the data pipeline was made around Dec 30, 2020 and Jan 26, 2021.
- **Look for a pattern in the 450 records.** Check what else the 450 records have in common, using the other fields available on these events.
- **Run the coverage check after Jan 31, 2021.** This will show whether coverage of these five fields recovered or is still low.
- **Fill in the gaps in the daily results.** Get the individual-day coverage for the days after Jan 29, 2021 up to Jan 31, 2021, which are not in the check results.
- **Check whether the `shipping_tier` gap is a separate problem.** `shipping_tier` is missing on 1533 records, which is more than the 450 affected here. Confirm whether this needs its own investigation.

## Acceptance criteria
- `transaction_id`, `value`, `purchase_revenue`, `tax` and `payment_type` each have at least 99% coverage on `purchase` events.
- No day is flagged as more than 10 points below typical daily coverage, or below the previous 7 days combined, for any of these fields.
- There is a documented decision on how revenue, order and average order value reporting treats the 450 affected records for Nov 1, 2020 – Jan 31, 2021. For example, they could be recovered from the order system, excluded, or flagged.