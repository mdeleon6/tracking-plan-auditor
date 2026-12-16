# Most records with products in add_to_cart, select_item, view_item and view_item_list carry exactly 12 products, from Nov 1, 2020 to Jan 31, 2021

**Event:** add_to_cart, select_item, view_item, view_item_list
**Found by:** · **Date found:** · **Severity:** High

## Description
An automated check found that `add_to_cart`, `select_item`, `view_item` and `view_item_list` each carry exactly 12 products on most of their records with products. No record in any of these events carries more than 12 products. The check flags an event when at least 50% of its records with products carry the same number of products, and that number is above 1.

The tracking plan does not say how many products each event should carry, so the check results cannot show what the correct number is. The cause of the pattern is not known.

## Evidence (Nov 1, 2020 to Jan 31, 2021)
- `add_to_cart`: 53094 of 58543 records with products (90.7%) carry exactly 12 products. No record carries more than 12.
- `select_item`: 25085 of 31006 records with products (80.9%) carry exactly 12 products. No record carries more than 12.
- `view_item`: 219633 of 241876 records with products (90.8%) carry exactly 12 products. No record carries more than 12.
- `view_item_list`: 43 of 43 records with products (100.0%) carry exactly 12 products. No record carries more than 12.
- Checked and not flagged: `begin_checkout`, `purchase`, `select_promotion`, `view_promotion`. Not being flagged only means these events did not meet the check's rule. It does not confirm that their product data is correct.
- The check results do not include a breakdown by day. They also do not include the number of records without products for each event. Because of this, it is not known whether the pattern covers the whole period or starts on a particular date.
- Source: automated repeated-product-count check.

## Impact
According to the tracking plan, these events are used in:
- `add_to_cart`: add-to-cart rate, cart-to-purchase conversion rate, checkout funnel
- `select_item`: product list click-through rate, item selection reporting
- `view_item`: product views, view-to-cart rate, product performance by country and platform
- `view_item_list`: product list views, list-to-product funnel step

The severity is High because `add_to_cart` feeds the add-to-cart rate and the cart-to-purchase conversion rate, which are key business numbers. If any of these rates, or product-level versions of them, are calculated from the products attached to each record, they cannot be trusted until the product counts are explained. The check results do not say how these rates are calculated. If they count events only and do not use the attached products, the overall rates may not depend on this problem, but that is not confirmed.

Product-level reporting is at risk across all of the flagged events, including product views, product performance by country and platform, and item selection reporting. The attached products may not match the products the user actually viewed, selected or added.

One possible explanation, not confirmed, is that these events attach a fixed list of up to 12 products, rather than only the products involved in the user's action. The fact that no record carries more than 12 products may point to a limit, but this is also unconfirmed.

## Suggested next steps
- Ask the tracking plan owner to define how many products each of the flagged events should carry. For example, whether `add_to_cart` should carry only the products added.
- Review how the products are attached to each event to find out whether a list of up to 12 products is being sent and why.
- Confirm how the add-to-cart rate, cart-to-purchase conversion rate and view-to-cart rate are calculated, and whether they use the products attached to each record.
- Get a breakdown by day of the share of records with 12 products for each event, to find out whether the pattern covers the whole period or starts on a specific date.
- Look at the records that do not carry 12 products to see how they differ from those that do.

## Acceptance criteria
- The tracking plan states the expected number of products for `add_to_cart`, `select_item`, `view_item` and `view_item_list`.
- Each of these events carries only the products the tracking plan defines for it.
- The repeated-product-count check no longer flags these events, or any remaining flag is explained and accepted by the tracking plan owner.
- Any metric listed in the Impact section that uses the attached products is reviewed for this period, and its users are told whether figures from Nov 1, 2020 to Jan 31, 2021 can be relied on.