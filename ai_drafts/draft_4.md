# 7.9% of purchases are missing `transaction_id`, `value`, `purchase_revenue`, `tax` and `payment_type` from Nov 1, 2020 to Jan 31, 2021

**Event:** purchase
**Found by:** · **Date found:** · **Severity:** High

## Description
Some `purchase` events are arriving without five fields that revenue and order reporting depend on: `transaction_id`, `value`, `purchase_revenue`, `tax` and `payment_type`. Each field has 92.1% coverage, below the check's required coverage of 0.99.

The five fields go missing together. Each one is missing on 450 records, and every pair of them overlaps on all 450 records. The same 450 purchases are therefore missing all five fields. These 450 records also have no `shipping_tier`.

Most of the gap is concentrated on specific dates. Coverage fell sharply on Dec 30, 2020 and returned to normal on the next day with data. Coverage fell again from Jan 26, 2021 and stayed low through the end of the data period on Jan 31, 2021. The check results do not say whether coverage recovered after Jan 31.

## Evidence (Nov 1, 2020 – Jan 31, 2021)
**Overall coverage** (required field coverage check)
- `transaction_id`, `value`, `purchase_revenue`, `tax` and `payment_type` each have 92.1% coverage. They are each missing on 7.9% of events, which is 6.9 percentage points short of the threshold.
- All five fields are measured per event. `purchase_revenue` is stored in `ecommerce`. The other four are stored in `event_params`.
- The check results do not include the total number of purchase events in the period.

**Fields missing together**
- Every pair among the five fields overlaps on all 450 records. About 36 would be expected if the fields went missing independently.
- Each of the five fields also overlaps with `shipping_tier` on 450 records. About 121 would be expected if they went missing independently.
- `shipping_tier` is missing on 1533 records in total. It is not one of the fields flagged in this check, and its wider gap may need its own ticket.

**Days with unusually low coverage compared with typical daily coverage**
- The five fields have a typical daily coverage of 96.3%.
- On the flagged days below, 247 records were missing the fields.
- The check results do not show how the remaining missing records are spread across the other days.

| Date | Purchases with the fields | Coverage |
|---|---|---|
| Dec 30, 2020 | 22 of 37 | 59.5% |
| Jan 26 – Jan 31, 2021 | 50 of 282 | 17.7% |

**Days with unusually low coverage compared with the previous 7 days with data**
The results below are identical for all five fields.

| Date | Purchases with the fields | Coverage | Previous 7 days combined | Next day with data |
|---|---|---|---|---|
| Dec 30, 2020 | 22 of 37 | 59.5% | 98.0% | 100.0% (back within 10 points) |
| Jan 26, 2021 | 22 of 55 | 40.0% | 91.5% | 22.2% (still more than 10 points below) |
| Jan 27, 2021 | 12 of 54 | 22.2% | 85.1% | 7.2% (still more than 10 points below) |
| Jan 28, 2021 | 5 of 69 | 7.2% | 76.1% | 11.1% (still more than 10 points below) |
| Jan 29, 2021 | 6 of 54 | 11.1% | 62.2% | 16.1% (still more than 10 points below) |

Notes on the table above:
- The "previous 7 days combined" figure for Jan 27 to Jan 29 includes the earlier low days from Jan 26 onward.
- Jan 30 and Jan 31 are not listed individually in the check results. Their coverage is only included in the Jan 26 – Jan 31 total in the earlier table.

## Impact
These purchases have no `value`, `purchase_revenue` or `tax`. Revenue, average order value and revenue before and after tax will therefore not include them. The check results do not include the amount of revenue involved.

The missing `transaction_id` causes three further problems:
- These purchases cannot be reliably deduplicated.
- They cannot be matched to the order system.
- They may be miscounted in order counts, depending on how the counts handle a missing ID.

Orders and revenue by payment type will also leave these purchases out.

The effect is strongest in late January. From Jan 26, 2021, most purchases are missing these fields, so revenue and order trends for the final days of the period will be heavily understated or unreliable.

The check results only show what was received. They do not show whether these 450 records are real, complete purchases that lost their fields, or something else. They also do not show whether purchases on other days are complete.

**Severity:** High. Revenue, average order value and order counts are key business numbers, and all of them depend on the missing fields.

**Possible cause (unconfirmed):** All five fields, plus `shipping_tier`, go missing on exactly the same records. This could point to one shared part of the purchase tracking that sometimes fails to send them. This is not confirmed. The Dec 30 drop and the drop from Jan 26 may also have different causes.

## Suggested next steps
- Find out whether the drop that started on Jan 26, 2021 continues after Jan 31, 2021, which is outside the period covered by these check results.
- Find out what changed in purchase tracking on or around Dec 30, 2020 and Jan 26, 2021, such as releases, configuration changes or checkout changes. Record whether any change is confirmed to line up with these dates.
- Compare the 450 records with the order system using any other available identifiers or timestamps. This will show whether they are real orders and whether they duplicate purchases that were recorded with full fields.
- Get the total number of purchase events in the period, and a per-day breakdown for Jan 30 and Jan 31, 2021. Neither is included in the check results.
- Find out which days hold the missing records that fall outside the flagged days.
- Review whether the wider `shipping_tier` gap (1533 records) needs its own ticket, apart from the 450 records it shares with this problem.

## Acceptance criteria
- `transaction_id`, `value`, `purchase_revenue`, `tax` and `payment_type` each reach at least 0.99 coverage on `purchase` events.
- No days are flagged by either daily coverage check for these fields.
- For Dec 30, 2020 and Jan 26 – Jan 31, 2021, the missing values are either recovered or the affected records are documented. Revenue and order reporting must clearly state how these records are handled.