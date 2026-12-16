# `add_to_cart` arrived at below 50% of its typical volume on 6 days from Nov 1, 2020 to Jan 3, 2021

**Event:** add_to_cart
**Found by:** · **Date found:**
**Severity:** High

## Description
An automated low-volume check flagged 6 days on which far fewer `add_to_cart` events were received than usual. The data period checked runs from Nov 1, 2020 to Jan 31, 2021. A day is flagged when the event count falls below 50% of its typical count. "Typical" means the median count for that weekday.

On the lowest days, almost no events were received:
- Nov 1, 2020 had 4 events against a typical 473.
- Nov 20, 2020 had 15 events against a typical 572.

The check results show only what was received. They do not show whether add-to-cart activity was actually low on these days or whether events were not recorded or sent.

This event also has stretches with no rows at all while other events still arrived: Nov 2, 2020 to Nov 15, 2020 and Nov 21, 2020 to Nov 24, 2020. A separate missing-day ticket covers those days, so they are not part of this ticket.

## Evidence (Nov 1, 2020 to Jan 31, 2021)
- Check: low volume. A day is flagged when the count is below 50% of the median for that weekday.
- Number of flagged days: 6.
- Nov 1, 2020: 4 events, typical 473, 0.8% of typical.
- Nov 16, 2020: 85 events, typical 585, 14.5% of typical.
- Nov 19, 2020: 187 events, typical 642, 29.1% of typical.
- Nov 20, 2020: 15 events, typical 572, 2.6% of typical.
- Nov 25, 2020: 297 events, typical 665, 44.7% of typical.
- Jan 3, 2021: 229 events, typical 473, 48.4% of typical.
- None of the flagged dates has a holiday name next to it, so none of them is on the tracking plan's holiday calendar.
- The check results do not include counts for other events on these days. They also do not include total `add_to_cart` volume for the period or the share of that volume affected by these days.

## Impact
According to the tracking plan, `add_to_cart` is used in the add-to-cart rate, the cart-to-purchase conversion rate and the checkout funnel. These are conversion rates, which are key business numbers. That is why this ticket is rated High. The tracking plan also rates this event High if it stopped arriving entirely.

If add-to-cart activity really happened on these days but was not received, both conversion rates and the funnel would be wrong on those days:
- The add-to-cart rate would look too low.
- The cart-to-purchase rate could look too high.

This could also shift weekly, monthly or period totals that include these days. The check results do not say whether the low counts reflect real behavior or missing events. Until that is known, these rates cannot be trusted for the flagged days.

Five of the 6 flagged days fall in November 2020, the same month as the two no-row stretches in the separate ticket. A shared cause is possible but unconfirmed. Appearing in the same month does not show that these problems are related.

## Suggested next steps
- For each flagged day, find out whether add-to-cart activity was actually low or whether events were not recorded or sent.
- Compare other events on the same 6 days, especially those in the checkout funnel. This would show whether the drop is limited to `add_to_cart`. Those counts are not in the check results.
- Check with the owner of the separate missing-day ticket whether the November flagged days are linked to the no-row stretches. Treat any link as unconfirmed until it is checked.
- If missing events can be re-sent or recovered, re-run the low-volume check on the 6 days.
- Until this is resolved, mark or exclude the flagged days in any report of add-to-cart rate, cart-to-purchase conversion rate or the checkout funnel.

## Acceptance criteria
- Each of the 6 flagged days is either at or above 50% of its typical count when the low-volume check is re-run, or documented with confirmed evidence that activity was genuinely low on that day.
- Reports of add-to-cart rate, cart-to-purchase conversion rate and the checkout funnel state how the flagged days are handled for Nov 1, 2020 to Jan 31, 2021.