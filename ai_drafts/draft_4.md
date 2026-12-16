# 7.9% of purchases are missing `transaction_id`, `value`, `purchase_revenue`, `tax` and `payment_type` from Nov 1, 2020 to Jan 31, 2021

**Event:** purchase
**Found by:**
**Date found:**
**Severity:** High

## Description
Five required fields on the `purchase` event are each missing on 7.9% of purchases from Nov 1, 2020 to Jan 31, 2021. The fields are `transaction_id`, `value`, `purchase_revenue`, `tax` and `payment_type`. Each has 92.1% coverage, meaning it is present on 92.1% of purchases. The required level is 99%, so each field is 6.9 percentage points short.

These fields go missing together. Each one is missing on 450 records. For every pair of the five fields, the check results count 450 records missing both. So the same 450 purchases are missing all five fields. If the fields went missing independently, the check would expect about 36 records per pair. All 450 of these purchases are also missing `shipping_tier`.

The missing records cluster in two periods:
- **Dec 30, 2020:** coverage dropped for one day, then returned to normal on the next day with data.
- **Jan 26, 2021 to Jan 31, 2021:** coverage dropped and stayed low through the end of the data period. It was 40.0% on Jan 26, 2021, 22.2% on Jan 27, 2021, 7.2% on Jan 28, 2021 and 11.1% on Jan 29, 2021.

These two periods account for 247 of the 450 records. The rest are on other days, and the check results do not break them down by day.

The check results do not show why these fields are missing. Seeing the fields missing together does not by itself prove they share a cause.

## Evidence (Nov 1, 2020 to Jan 31, 2021)
- **Overall:** `transaction_id`, `value`, `purchase_revenue`, `tax` and `payment_type` each have 92.1% coverage. The 99% threshold is missed by 6.9 percentage points. Each field is missing on 450 records.
- **Shared missing records:** every pair of the five fields has 450 records missing both. About 36 per pair would be expected if they went missing independently.
- **Overlap with `shipping_tier`:** each of the five fields has 450 records missing both it and `shipping_tier`.
  - `shipping_tier` is missing on 1533 records.
  - About 121 shared records would be expected if they went missing independently.
  - The check results do not show `shipping_tier` coverage or whether that field was flagged.
- **Days far below the fields' typical daily coverage of 96.3%:** all five fields were flagged on these days, which together have 247 missing records. Each drop is more than 10 percentage points and too large to be chance, based on a binomial test corrected for the number of days and fields checked.
  - Dec 30, 2020: 22 of 37 purchases had the fields (59.5%).
  - Jan 26, 2021 to Jan 31, 2021: 50 of 282 purchases had the fields (17.7%).
- **Days far below the previous 7 days with data combined:** each drop is more than 10 percentage points and too large to be chance. All five fields show identical figures on each day.

| Day | Coverage | Previous 7 days combined | Next day with data | Status on next day with data |
|---|---|---|---|---|
| Dec 30, 2020 | 22 of 37 (59.5%) | 98.0% | 100.0% | Back within 10 points |
| Jan 26, 2021 | 22 of 55 (40.0%) | 91.5% | 22.2% | Still more than 10 points below |
| Jan 27, 2021 | 12 of 54 (22.2%) | 85.1% | 7.2% | Still more than 10 points below |
| Jan 28, 2021 | 5 of 69 (7.2%) | 76.1% | 11.1% | Still more than 10 points below |
| Jan 29, 2021 | 6 of 54 (11.1%) | 62.2% | 16.1% | Still more than 10 points below |

- **Days after Jan 29, 2021:** the previous-7-days check does not flag any later day individually. The check results note that once a lower level becomes normal, later days are no longer flagged, so this does not mean coverage recovered. The next day with data after Jan 29, 2021 had 16.1% coverage, but its date is missing from the check results. These later days fall within the Jan 26, 2021 to Jan 31, 2021 period above, which had 17.7% coverage.
- **After the data period:** the data ends on Jan 31, 2021. The check results do not show whether coverage recovered after that date.

## Impact
This is **High** because the missing fields feed key business numbers.
- **Revenue and average order value:** these depend on `value` and `purchase_revenue`. For 450 purchases, both are missing, so revenue and average order value cannot be trusted for this period.
- **Order counts:** these depend on `transaction_id`, which is also used to remove duplicate purchases and to match orders to the order system. Without it, these 450 purchases cannot be checked for duplicates or matched to an order. This means order counts cannot be trusted either.
- **Tax reporting:** revenue before and after tax depends on `tax`.
- **Payment type breakdowns:** orders and revenue split by payment type depend on `payment_type`.

The problem is worst from Jan 26, 2021 to Jan 31, 2021, when only 17.7% of purchases had these fields. Any reporting on that period is heavily affected. Comparisons between that period and earlier periods will also be misleading.

The purchases that do have these fields should not be taken to mean totals are complete or unaffected.

## Suggested next steps
- **Find out whether coverage recovered after Jan 31, 2021.** The check results end on that date, and the data show no recovery by then.
- **Look for changes to how the `purchase` event is sent** around Dec 30, 2020 and Jan 26, 2021. Treat any match as a lead to confirm, not as a confirmed cause.
- **Compare against the order system,** using any method other than `transaction_id`, for Dec 30, 2020 and Jan 26, 2021 to Jan 31, 2021. This shows whether these 450 purchase events are real orders, duplicates or neither.
- **Investigate the records outside the two flagged periods.** Of the 450, 247 fall in those periods. Get a daily breakdown for the rest to see whether they are spread evenly or form smaller clusters.
- **Get the daily coverage for the days after Jan 29, 2021** within the Jan 26, 2021 to Jan 31, 2021 period, since the check results do not give those days by date.
- **Check what the 450 records have in common** beyond the missing fields.
- **Agree how revenue, order and tax reporting should treat these 450 records** until the gap is fixed. Then note that treatment in reports covering Nov 1, 2020 to Jan 31, 2021.

## Acceptance criteria
- `transaction_id`, `value`, `purchase_revenue`, `tax` and `payment_type` each have at least 99% coverage on `purchase` events.
- No days are flagged for these fields by the daily coverage checks.
- For Nov 1, 2020 to Jan 31, 2021, the 450 affected purchases are either filled in with their missing values or documented, with an agreed rule for how reports handle them.