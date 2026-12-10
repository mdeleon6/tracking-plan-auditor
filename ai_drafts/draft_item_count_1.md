# Most records with products on four events carry exactly 12 products (Nov 1, 2020 – Jan 31, 2021)

**Event:** add_to_cart, select_item, view_item, view_item_list
**Found by:** · **Date found:**
**Severity:** High

## Description
An automated check looked for events where the same number of products, above 1, appears again and again. It flags an event when at least 50% of its records with products carry the same product count. Four events were flagged for Nov 1, 2020 to Jan 31, 2021. On each of them, most records with products carry exactly 12 products, and no record carries more than 12.

The tracking plan does not say how many products each event should carry. So the check results cannot show whether 12 products per record is correct or a fault.

One possible explanation is that these events record a whole group of products, such as a full list shown on a page, instead of the single product the user acted on. This has not been confirmed. It is also possible that 12 products per record is the intended behavior.

## Evidence (Nov 1, 2020 – Jan 31, 2021)
- `add_to_cart`: 53094 of 58543 records with products (90.7%) carry exactly 12 products. No record carries more than 12.
- `select_item`: 25085 of 31006 records with products (80.9%) carry exactly 12 products. No record carries more than 12.
- `view_item`: 219633 of 241876 records with products (90.8%) carry exactly 12 products. No record carries more than 12.
- `view_item_list`: 43 of 43 records with products (100.0%) carry exactly 12 products. No record carries more than 12.
- Checked and not flagged: `begin_checkout`, `purchase`, `select_promotion`, `view_promotion`.
- Not in the check results:
  - The total number of records for each event, including records without products.
  - The product counts of the records that do not carry exactly 12.
  - Whether the 12 products in a record are different products or repeats.
  - A breakdown by day, country or platform.

## Impact
According to the tracking plan, these events feed the following reports:
- `add_to_cart`: add-to-cart rate, cart-to-purchase conversion rate and the checkout funnel.
- `select_item`: product list click-through rate and item selection reporting.
- `view_item`: product views, view-to-cart rate, and product performance by country and platform.
- `view_item_list`: product list views and the list-to-product funnel step.

Suppose each of these records should describe only the product the user acted on. In that case, any report that counts products instead of events would count many products that were not viewed, selected or added to the cart. Product-level reports would then credit the wrong products. Examples are product views, product performance by country and platform, and item selection reporting.

**Why this is rated High:** The cart-to-purchase conversion rate, add-to-cart rate and view-to-cart rate are conversion rates, which are key business numbers. The check results do not say whether these rates count events or products. Until that is confirmed, they cannot be trusted. If those rates turn out to be counted by event, and only product-level breakdowns are affected, Medium would be the better rating.

`purchase` was checked and not flagged. Even so, this ticket does not claim that revenue or order totals are correct, because the check results only cover the repeated-count pattern.

## Suggested next steps
- Ask the tracking plan owner how many products each of these four events is meant to carry, and add that to the tracking plan.
- For a sample of records with 12 products, check whether the products are different or repeated. Also check whether they include the product the user acted on.
- Confirm how the add-to-cart rate, cart-to-purchase conversion rate, view-to-cart rate and checkout funnel are calculated: by event or by product. Use the answer to confirm or lower the severity.
- Look at the records that do not carry exactly 12 products to see what product counts they have.
- Find out why only 43 `view_item_list` records with products appear in the period. The total number of `view_item_list` records is not in the check results.
- Check whether the pattern changes by day, country or platform. That breakdown is not in the check results.

## Acceptance criteria
- The tracking plan states the expected number of products for `add_to_cart`, `select_item`, `view_item` and `view_item_list`.
- Records on these four events carry the number of products the tracking plan specifies, and the repeated-count check no longer flags them, unless the plan confirms that 12 is expected.
- There is a written statement of whether each listed metric is calculated by event or by product, and whether it was affected in Nov 1, 2020 – Jan 31, 2021.