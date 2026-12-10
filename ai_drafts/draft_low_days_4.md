# `add_to_cart` volume fell below 50% of typical on 6 days between Nov 1, 2020 and Jan 31, 2021

**Event:** add_to_cart
**Found by:** · **Date found:**
**Severity:** High

## Description
The automated low-volume check flagged 6 days on which far fewer `add_to_cart` events arrived than usual. A day is flagged when its count is below 50% of the typical count for that day. "Typical" means the median count for the same weekday within the data period.

On two of the flagged days, the count was almost nothing: 0.8% of typical on Nov 1, 2020 and 2.6% of typical on Nov 20, 2020. On the other four flagged days, the count was between 14.5% and 48.4% of typical.

The check results do not show why the counts are low. They cannot tell whether fewer people added items to their carts on these days or whether events were not received. Both remain possible.

## Evidence (Nov 1, 2020 – Jan 31, 2021)
- Check: low volume (count below 50% of the weekday median).
- Number of flagged days: 6.
- Nov 1, 2020: 4 events, typical 473, 0.8% of typical.
- Nov 16, 2020: 85 events, typical 585, 14.5% of typical.
- Nov 19, 2020: 187 events, typical 642, 29.1% of typical.
- Nov 20, 2020: 15 events, typical 572, 2.6% of typical.
- Nov 25, 2020: 297 events, typical 665, 44.7% of typical.
- Jan 3, 2021: 229 events, typical 473, 48.4% of typical.
- None of the flagged dates has a holiday name next to it in the check results. According to the check results, this means none of them is on the tracking plan's holiday calendar.
- The check results also list days when `add_to_cart` had no rows at all while other events were still arriving:
  - Nov 2, 2020 to Nov 15, 2020
  - Nov 21, 2020 to Nov 24, 2020
  
  Those days are covered in a separate missing-day ticket and are not part of this one. The check results do not say whether those days and the flagged days are related.

## Impact
According to the tracking plan, `add_to_cart` feeds three reports:
- the add-to-cart rate
- the cart-to-purchase conversion rate
- the checkout funnel

The add-to-cart rate and the cart-to-purchase conversion rate are key business numbers. Both are calculated directly from this event's count. For any reporting period that includes the flagged days, these rates cannot be trusted until the low counts are explained. This is why the severity is High.

The effect could go in either direction:
- If events were not received, the add-to-cart rate will look too low.
- If events were not received, the cart-to-purchase rate may look too high, because fewer carts would be counted against the purchases.
- If the low counts reflect real behavior, the rates may be accurate.

The check results do not show which of these applies.

The tracking plan rates this event High if it stops arriving entirely. On these 6 days the event did still arrive, but at reduced volume. Rows arriving on a day does not show that the data for that day is complete.

## Suggested next steps
- Find out whether the low counts on the 6 flagged days reflect real activity or events that were not received. For example, compare them with other events on the same days, such as `purchase`.
- Check with the team that owns `add_to_cart` tracking whether any releases, outages or configuration changes affected the event on or around the flagged dates. The check results do not mention any such change.
- Coordinate with the owner of the separate missing-day ticket. If both issues turn out to have one cause, they can be fixed together. A shared cause is not confirmed.
- Until this is resolved, mark or exclude the flagged days in reports of add-to-cart rate, cart-to-purchase conversion rate and the checkout funnel.

## Acceptance criteria
- Each of the 6 flagged days is either:
  - explained and documented as real behavior, or
  - corrected so that the `add_to_cart` count is no longer below 50% of its typical count.
- When the low-volume check is rerun for Nov 1, 2020 to Jan 31, 2021, it reports no unexplained flagged days for `add_to_cart`.
- Reports that use add-to-cart rate, cart-to-purchase conversion rate or the checkout funnel state how the flagged days are handled.