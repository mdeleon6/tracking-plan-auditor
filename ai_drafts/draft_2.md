# 2.5% of products in `begin_checkout` are missing five item fields from Nov 1, 2020 to Jan 31, 2021

**Event:** begin_checkout
**Found by:** · **Date found:** · **Severity:** Medium

## Description
An automated check flagged five required product fields in the `begin_checkout` event between Nov 1, 2020 and Jan 31, 2021. The check measures each field per product, inside the event's `items` list. A field is flagged when it is present on less than 99% of products.

Each of the five fields (`item_id`, `item_name`, `item_category`, `price` and `quantity`) is present on 97.5% of products and missing on 2.5%. That is 1.5 percentage points below the 99% threshold.

The check results do not show whether the same products are missing all five fields, or whether each field is missing on different products. They also do not give a cause.

## Evidence (Nov 1, 2020 – Jan 31, 2021)
- Check: required field coverage, with a 99% coverage threshold.
- Level measured: per product, in `items`.
- Coverage of each flagged field: 97.5%.
- Share missing for each flagged field: 2.5%.
- Gap to threshold: 1.5 percentage points.
- What each flagged field is used for, according to the check results:
  - `item_id`: checkout funnel by exact product version, such as colour or size.
  - `item_name`: checkout funnel by product name, grouping all versions.
  - `item_category`: checkout funnel by category.
  - `price`: value of carts entering checkout.
  - `quantity`: units entering checkout.
- Missing from the check results:
  - The number of products and `begin_checkout` events checked.
  - The number of products missing each field.
  - A breakdown by day, so it is unknown whether the gap is spread across the period or limited to certain dates.
  - Whether the missing values affect the same products across all five fields.

## Impact
These are the effects on reporting:
- Product, product-version and category breakdowns of the checkout funnel will leave out the products that are missing `item_id`, `item_name` or `item_category`.
- Cart value entering checkout will be understated for products missing `price`.
- Units entering checkout will be understated for products missing `quantity`.

The check results do not show how much these breakdowns and totals are understated, because product counts are not given.

**Why Medium:** All five fields are used for breakdowns of the checkout funnel or for secondary totals measured at the start of checkout. None of them is listed as used for revenue, orders, units sold or overall conversion rates. If any of those key numbers is found to depend on these fields, the severity should be reviewed.

The check only covers whether these fields are filled in on products that were received. It does not show whether all `begin_checkout` events were received.

## Suggested next steps
- **Get counts:** Pull the number of products checked and the number missing each field, so the size of the gap is known in absolute terms.
- **Check timing:** Break coverage down by day to see whether the missing values are spread across Nov 1, 2020 to Jan 31, 2021 or limited to specific dates.
- **Check overlap:** Find out whether the products missing one field are also missing the other four. If they are, investigate them as one group.
- **Look for a pattern:** Compare the affected products by any fields they still have, such as category, product or event attributes, to see what they have in common.
- **Check downstream reports:** Confirm that no revenue, order, units sold or conversion reporting relies on these `begin_checkout` item fields, so the severity can be confirmed.

## Acceptance criteria
- `item_id`, `item_name`, `item_category`, `price` and `quantity` are each present on at least 99% of products in `begin_checkout` when the required field coverage check is run again.
- Any analysis of the checkout funnel by product, version or category, and any figures for cart value or units entering checkout from this period, note that 2.5% of products are missing these fields.