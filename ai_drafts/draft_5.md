# 2.8% of purchase products are missing `item_id`, `item_name`, `item_category`, `price` and `quantity` from Nov 1, 2020 to Jan 31, 2021

**Event:** purchase
**Found by:** · **Date found:** · **Severity:** High

## Description
The required field coverage check flagged five product-level fields on the `purchase` event. The check flags a field when fewer than 99% of products have it filled in. Each of the five fields has 97.2% coverage, so 2.8% of products are missing each field.

These fields sit inside the `items` list of each purchase and are counted per product, not per purchase.

All five fields have the same coverage. This does not prove that the same products are missing all five fields, or that the gaps share a cause. The check results do not show which products are affected.

## Evidence (Nov 1, 2020 to Jan 31, 2021)
- Check: required field coverage. Threshold: 99% coverage.
- Flagged fields, all measured per product in `items`, each with 97.2% coverage (2.8% missing, 1.8 percentage points below the threshold):
  - `item_id`: used for revenue and units by exact product version, such as colour or size.
  - `item_name`: used for revenue and units by product name, grouping all versions.
  - `item_category`: used for revenue by category.
  - `price`: used for revenue by product and average selling price.
  - `quantity`: used for units sold and revenue by product.
- The following information is not in the check results:
  - The number of products or purchases affected.
  - A day-by-day breakdown, so it is unknown whether the gap is spread across the period or limited to certain dates.
  - Whether the same products are missing all five fields.
  - Whether any purchase-level fields are also missing on the affected purchases.

## Impact
Units sold is a key business number. It depends on `quantity`, which is missing on 2.8% of products. Units sold for this period cannot be fully trusted, so this ticket is rated High.

Product-level reporting is also affected:
- Revenue and units by product version depend on `item_id`.
- Revenue and units by product name depend on `item_name`.
- Revenue by category depends on `item_category`.
- Revenue by product and average selling price depend on `price`.

These breakdowns will leave out, or fail to group, any products that are missing the fields they rely on.

The check results do not say whether total purchase revenue is calculated from these product fields. It is unknown whether total revenue is affected.

## Suggested next steps
- Find out whether the same products are missing all five fields, or whether different products are missing different fields.
- Get the number of affected products and purchases, broken down by day, to see whether the gap is concentrated on particular dates or spread across the whole period.
- Look at what the affected products have in common, such as product type, platform or app version, to help locate where the values are being lost.
- Confirm how units sold is calculated. Find out whether products without `quantity` are dropped or counted some other way, so the effect on reported units can be understood.
- Confirm whether total purchase revenue is built from `price` and `quantity`, or comes from a separate purchase-level field. This will show whether revenue totals are also affected.

## Acceptance criteria
- `item_id`, `item_name`, `item_category`, `price` and `quantity` each reach at least 99% coverage in the required field coverage check on `purchase` events.
- The products missing these fields from Nov 1, 2020 to Jan 31, 2021 are identified and counted. Reports on units sold and product-level revenue for this period note the gap until it is fixed or explained.