# Five item fields are each missing on 2.8% of products in `purchase` events from Nov 1, 2020 to Jan 31, 2021

**Event:** purchase
**Found by:** · **Date found:**
**Severity:** High

## Description
The automated required field coverage check flagged five fields on the `purchase` event. All five sit in the `items` list and are measured per product, not per purchase. Each field is filled in for 97.2% of products and missing for 2.8%. The check flags a field when its coverage is below 99%, so each field is 1.8 percentage points short of that threshold.

The five fields have the same coverage. The check results do not show whether the same products are missing all five fields, or whether different products are missing different fields. The matching numbers do not prove the gaps share a cause. The check results do not give a cause.

## Evidence (Nov 1, 2020 – Jan 31, 2021)
- Check: required field coverage, threshold 99%.
- Flagged fields, each with 97.2% coverage (2.8% missing, 1.8 percentage points below threshold):
  - `item_id` (items, per product)
  - `item_name` (items, per product)
  - `item_category` (items, per product)
  - `price` (items, per product)
  - `quantity` (items, per product)
- Not in the check results:
  - number of products or purchases checked
  - number of products missing each field
  - number of purchases with at least one affected product
  - daily or weekly breakdown
  - whether the gaps overlap across fields

## Impact
According to the check results, these fields are used in:
- `quantity`: units sold, revenue by product
- `price`: revenue by product, average selling price
- `item_id`: revenue and units by exact product version, such as colour or size
- `item_name`: revenue and units by product name, grouping all versions
- `item_category`: revenue by category

The severity is High because units sold is a key business number. The check results list it as depending on `quantity`, which is missing for 2.8% of products. Any units sold figure for this period built from `quantity` may be incomplete. Revenue by product, by category and by product version, as well as average selling price, may also be incomplete or wrong, because products missing these fields cannot be counted, priced or grouped correctly.

The check results do not say whether total purchase revenue is calculated from item `price` and `quantity`. Treat total revenue as possibly affected until this is confirmed.

The check results do not include a breakdown by date. It is not known whether the gaps are spread across the whole period or concentrated on certain days, so any part of this period could be affected.

## Suggested next steps
- Get the counts behind the 2.8% for each field: products checked, products missing the field, and purchases containing at least one affected product.
- Check whether the same products are missing all five fields or whether the gaps fall on different products.
- Break coverage down by day to see whether the gaps start, stop or cluster on specific dates.
- Confirm how units sold and total revenue are calculated for reporting. Do they depend on item-level `quantity` and `price`?
- Look at what the affected products have in common, such as product type or how they were added to the purchase, to help find the cause.

## Acceptance criteria
- `item_id`, `item_name`, `item_category`, `price` and `quantity` are present on every product in `purchase` events. At a minimum, each field meets the check's 99% coverage threshold.
- The affected products from Nov 1, 2020 to Jan 31, 2021 are identified and counted. Reports of units sold and product-level revenue for this period note the gap, or are corrected if the data can be restored.