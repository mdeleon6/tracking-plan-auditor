# `add_payment_info` fell below 50% of typical daily volume on 10 days between Dec 26, 2020 and Jan 13, 2021

**Event:** add_payment_info
**Found by:** · **Date found:** · **Severity:** High

## Description
The `add_payment_info` event was received at less than 50% of its typical daily count on 10 days in the data period Nov 1, 2020 to Jan 31, 2021. "Typical" here means the median count for the same weekday. The flagged days fall between Dec 26, 2020 and Jan 13, 2021. The lowest was Jan 2, 2021, at 31.5% of typical.

The check results show only how many events were received. They do not show whether customers actually entered payment details less often on these days, or whether events were sent but not received. Both are possible, and neither has been confirmed.

None of these 10 dates have a holiday name in the check results. That means none of them is on the tracking plan's holiday calendar.

## Evidence (Nov 1, 2020 – Jan 31, 2021)
- Check: low volume. A day is flagged when an event's count is below 50% of its typical count for that weekday.
- Flagged days for `add_payment_info`:
  - Dec 26, 2020: 40 events, typical 89, 44.9% of typical
  - Dec 29, 2020: 67 events, typical 168, 39.9% of typical
  - Jan 2, 2021: 28 events, typical 89, 31.5% of typical
  - Jan 3, 2021: 33 events, typical 73.5, 44.9% of typical
  - Jan 5, 2021: 58 events, typical 168, 34.5% of typical
  - Jan 6, 2021: 93 events, typical 193, 48.2% of typical
  - Jan 7, 2021: 67 events, typical 136, 49.3% of typical
  - Jan 8, 2021: 81 events, typical 189, 42.9% of typical
  - Jan 9, 2021: 42 events, typical 89, 47.2% of typical
  - Jan 13, 2021: 92 events, typical 193, 47.7% of typical
- The event was also below threshold on 7 more days. On each of those days, many events dropped at once. A separate multi-event ticket covers them, and they are not counted in the 10 days above:
  - Dec 24, 2020: Christmas Eve, widely observed
  - Dec 25, 2020: Christmas Day, widely observed
  - Dec 30, 2020: no holiday named
  - Dec 31, 2020: New Year's Eve, widely observed
  - Jan 1, 2021: New Year's Day, widely observed
  - Jan 4, 2021: no holiday named
  - Jan 18, 2021: Martin Luther King Jr. Day, US only

  These holidays are possible, unconfirmed context for those 7 days only. They do not explain the 10 days in this ticket.
- The check results do not include the following information, which is needed to understand this problem:
  - counts for other checkout events, such as checkout start or purchase, on the 10 flagged days
  - any breakdown by country or platform
  - any sign of whether the drop is in tracking or in real customer activity

## Impact
The tracking plan lists `add_payment_info` as an input to two reports:
- the checkout funnel
- checkout conversion rate by country and platform

Checkout conversion rate is a key business number. On the 10 flagged days, conversion steps that pass through `add_payment_info` cannot be trusted until someone confirms whether the low counts reflect real behavior.

If the low counts are a tracking loss, the funnel would be distorted in two ways:
- The step into payment info would look weaker than it really was.
- The step from payment info to purchase would look stronger than it really was.

This effect is possible and unconfirmed.

The tracking plan rates this event High if it stops arriving entirely. Here the event kept arriving, but at reduced volume. The severity is still High because checkout conversion rate depends on this event on the affected days.

It is not known whether the drop is spread evenly or concentrated in certain countries or platforms. Because of that, the per-country and per-platform conversion rates for these days should also be treated as unreliable.

## Suggested next steps
- Compare `add_payment_info` with the funnel steps before and after it on the 10 flagged days. This will show whether the drop appears only at this step or across the whole checkout.
- Break down `add_payment_info` counts on the flagged days by country and platform. Check whether the drop is limited to particular segments, such as one app version or one platform.
- Review any release, deployment or data collection changes around these dates that could affect how this event is sent or received.
- Confirm with the owner of the multi-event ticket whether its findings also apply to any of these 10 days. Do not assume a shared cause.
- Until the cause is known, mark the 10 flagged days in checkout funnel and checkout conversion reporting as under review.

## Acceptance criteria
- Each of the 10 flagged days is classified, with supporting evidence, as one of the following:
  - a tracking or collection problem
  - a real drop in customer activity
- If a tracking problem is confirmed, it is fixed and the affected data is restored where possible. Any days that cannot be restored are documented as excluded or annotated in the checkout funnel and checkout conversion rate reports.
- A rerun of the low-volume check over the same period shows one of two outcomes:
  - these days are no longer flagged
  - they are still flagged but carry a documented, confirmed explanation