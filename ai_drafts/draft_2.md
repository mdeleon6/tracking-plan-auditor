# 2.5% of products in `begin_checkout` are missing `item_id`, `item_name`, `item_category`, `price` and `quantity` from Nov 1, 2020 to Jan 31, 2021

**Event:** begin_checkout
**Found by:** · **Date found:**
**Severity:** Medium

## Description
`begin_checkout` events record the products a customer takes into checkout. Each product carries details such as its ID, name, category, price and quantity. The automated required field coverage check flagged five of these product fields on `begin_checkout`. Each one is present on only 97.5% of products, so 2.5% of products are missing it. The check flags any field with coverage below 99%. These five fields are 1.5 percentage points short of that threshold.

The check results do not say why these fields are missing. They also do not show whether the same products are missing all five fields or whether different products are missing different fields.

## Evidence (Nov 1, 2020 to Jan 31, 2021)
- Check: required field coverage. A field is flagged when coverage is below 99%.
- Data period: Nov 1, 2020 to Jan 31, 2021.
- All five flagged fields are in `items` and are measured per product. Each has coverage of 97.5%, with 2.5% missing and a gap to threshold of 1.5 percentage points:
  - `item_id` is used in the checkout funnel by exact product version, such as colour or size.
  - `item_name` is used in the checkout funnel by product name, grouping all versions.
  - `item_category` is used in the checkout funnel by category.
  - `price` is used in the value of carts entering checkout.
  - `quantity` is used in units entering checkout.
- The check results do not include the following:
  - The number of products or `begin_checkout` events affected.
  - A breakdown by day, so it is unknown whether the gap is spread across the period or concentrated on certain dates.
  - Whether the missing values happen on the same products across the five fields.
  - Whether the same products are missing these fields on other events.

## Impact
For about 2.5% of products entering checkout, the checkout funnel cannot be broken down by product version, product name or category. Funnel views split by any of these will leave those products out or show them as unassigned. If the affected products are not spread evenly, some products or categories may look worse than others when they are not. The check results do not show which products are affected.

The value of carts entering checkout and the number of units entering checkout depend on `price` and `quantity`. These checkout-stage totals may be understated by the products missing those fields. The size of the effect cannot be worked out from the check results.

The severity is Medium because the affected uses are checkout-stage totals and product-level breakdowns of the checkout funnel. The check results do not list any of these fields as used in revenue, orders, units sold or conversion rates.

This rating would need to be reviewed if the same products turn out to be missing these fields on purchase events. The check results do not cover that.

## Suggested next steps
- Get the number of affected products and `begin_checkout` events. The check results only give a percentage.
- Break the missing values down by day within Nov 1, 2020 to Jan 31, 2021. This shows whether the gap is constant or started or stopped at a particular point.
- Check whether the same products are missing all five fields together, or whether the gaps are independent.
- Look for anything the affected products have in common, such as product type, site area or app version.
- Check whether the same products are also missing these fields on purchase events. If they are, revenue, orders or units sold could be affected, and the severity should be reassessed.
- Ask the team that owns the `begin_checkout` implementation how `items` is filled in. Find out whether there is a known case where product details are not sent.

## Acceptance criteria
- `item_id`, `item_name`, `item_category`, `price` and `quantity` on `begin_checkout` each reach at least 99% coverage per product in the required field coverage check for new data.
- The cause of the missing values is identified and recorded on this ticket.
- Analyses of the checkout funnel by product, category, cart value or units that use Nov 1, 2020 to Jan 31, 2021 note that 2.5% of products are missing these fields.