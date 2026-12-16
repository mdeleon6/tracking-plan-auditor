# Tracking Plan Auditor

Catches broken analytics tracking before it reaches dashboards.

**Live demo:** [tracking-plan-auditor.streamlit.app](https://tracking-plan-auditor.streamlit.app/), showing a saved run on the GA4 sample. Clone the repo to audit your own data, or to run it on the sample shop below.

**Status:** In progress. Automated checks, AI ticket drafting and a Streamlit app work on GA4 data in BigQuery and on data stored as one table per event in DuckDB. Next: packaging it as an application that runs without a Python setup.

## The problem
When tracking is broken, incorrect data can be presented or unnecessary time can be spent on cleaning the data. The breaking of tracking happens silently, unless you are looking into it you may never see the issue. Through experience I have witnessed this myself, where until an audit was done the extent of how broken the tracking was would never have been realized. 

A feature can look like it failed, or a campaign can look like it worked, when the real cause is broken tracking.

## What I found so far
- `view_item_list`: fires on ~0.03% of category page loads (expected ~100%)
- `select_item`: only tracked from Nov 23, 2020, so earlier trends look like a fake spike
- `purchase`: 7.9% of purchases have no `transaction_id`, rising to 82.3% from Jan 26–31, 2021 (cause not confirmed)
- `shipping_tier`: missing on 26.9% of purchases. Not sent until Nov 20, 2020, then missing on 5.6%, rising to 82.3% on Jan 26–31 alongside `transaction_id` (cause not confirmed)
- `add_to_cart`: no data on 18 of 92 days while purchases continued, and 90.7% of events list exactly 12 products, so the event alone doesn't show what was added (cause not confirmed)

**Found by the automated checks, beyond the manual audit**
- Dec 30, 2020: `transaction_id` and `purchase_revenue` on only 22 of 37 purchases, `shipping_tier` on 20
- Jan 24, 2021: add_to_cart `quantity` on only 39.5% of events for one day, plus Dec 25 (43.1%) and Dec 29, 2020 (39.9%), against a usual 53.3%
- `purchase_revenue` missing on the same 450 purchases as `transaction_id`
- Nov 1–12, 2020: purchase `transaction_id` arrived as a number instead of text in 456 values, switching over on Nov 11–12
- `refund`, `view_cart`, `add_to_wishlist` and `remove_from_cart` never arrive, though the plan lists them as active

Full write-ups: [`view_item_list`](findings/001-view-item-list.md), [`purchase`](findings/002-purchase-missing-transaction-id.md), [`shipping_tier`](findings/003-purchase-missing-shipping-tier.md), [`add_to_cart`](findings/004-add-to-cart-unreliable.md)

## Data
- [Google's public GA4 sample](https://developers.google.com/analytics/bigquery/web-ecommerce-demo-dataset) from the Google Merchandise Store (Nov 2020 – Jan 2021), the only large public GA4 export. Same format as any company's GA4 data today.
- A [sample shop](samples/README.md) in DuckDB with one table per event (the layout Segment and RudderStack use), built with 9 planted tracking bugs and a published answer key, so you can see exactly what the audit should find.

## How it works
**Data sources**
- Reads GA4 from BigQuery, or data stored as one table per event from DuckDB (chosen on the Setup page, or `source` in `settings.toml`). Both run the same checks
- Counts inside the database and downloads only totals (e.g. how many purchases sent each field on each day), never individual events. This keeps downloads small on large exports, and no user-level data leaves the warehouse
- On DuckDB, records whose `event_date` can't be read as a day (e.g. blank, or 01/07/2026, which could be January or July) are left out of every check. The app and the ticket text say how many there are and for which events, so they aren't mistaken for events that never arrived
- If a check can't apply to the data, the app says so and why, instead of showing an empty pass. For example, product counts are "Not run on this data" when each record holds one product

**Checks**
- Checks all four tracking plan files before any data query runs: a missing file or column, a row with more cells than the header (an unquoted comma), an unknown type, status, location or severity, a blank cell, a name with spaces around it, a calendar date that isn't a real day written YYYYMMDD, a dependency on an event `events.csv` doesn't list as active, a dependency listed twice or without a reason, active fields for an event `events.csv` doesn't list, or an active field listed twice for the same event (including two spellings of one column, like `Country` and `country`) stops the run with a message naming the file and column, instead of being checked wrongly. A field that moved can keep its old row as deprecated. On GA4, every required field outside `event_params` must name a column of the planned type in the export being audited (e.g. `device_category`, a string, or a nested column written with dots, like `traffic_source.medium`), read from BigQuery's own column list for those tables, so a typo is caught after one metadata query instead of failing a scan. Only the fields the audit reads are checked, so optional, deprecated and planned rows can name columns the export doesn't have. That works for the public sample and for a real export, whose column types differ
- Compares the tracking plan with the data: planned events that never arrive, events missing from the plan, and deprecated events still being sent. Each becomes a ticket, using the plan's severity rating (e.g. `refund` never arrived: High, because net revenue depends on it)
- Checks that required `event_params`, `items`, `ecommerce`, geo, device and top-level fields are present on at least 99% of their events or products. The plan sets how each field is measured, so a field expected on one product per event (e.g. add_to_cart `quantity`) is checked per event. A required `event_params` field that never appears is reported as never seen, not 0%, since a typo or renamed param in the plan looks the same as a param that is never sent. Coverage counts the records that sent a param, so a param sent twice on one record can't hide a gap
- Finds the days an event stopped arriving entirely, and the days nothing arrived at all (tracking down, or a day's data never loaded), which are reported once for every event. Events the plan marks as deprecated or planned are left out, as they aren't expected every day
- Flags days far below an event's typical count for that weekday. Typical counts ignore days with no data, deprecated and planned events are left out, and some false alarms are expected around holidays
- Finds days when a required field's coverage fell well below its normal level, on every event in the plan, grouped into stretches (e.g. transaction_id on 50 of 282 purchases on Jan 26–31). Found Dec 30, 2020, which the manual audit missed
- Finds lasting drops by comparing each day with the previous 7 days with data combined, and says whether the next day with data recovered (e.g. add_to_cart `quantity` fell from 87.9% to 57.0% on Dec 9, 2020 and stayed low; Jan 24, 2021 was a one-day dip)
- Counts each event's records missing two of its required fields together, and flags a pair only when they go missing together far more often than chance (e.g. the same 450 purchases lack transaction_id, value, tax, payment_type and purchase_revenue, where about 36 would be expected if they went missing independently)
- Checks that each field arrives as the type the plan sets, text or number, and lists the days when it didn't, including days when both types arrived (e.g. purchase `transaction_id` arrived as a number in 456 of 537 values on Nov 1–12, 2020, with both types on Nov 11–12)
- Checks event dependencies from the plan (e.g. select_item can't outnumber view_item_list), using GA4 funnel defaults the analyst can edit. Each day is compared with how the two events split over the whole period, so one stray record of a rare event isn't flagged. Works for web and apps alike
- Flags events where at least half of the records with products (`repeated_count_share`) carry the same product count above 1 (e.g. 90.7% of add_to_cart records carry exactly 12, and none carry more). Single-product records are ignored, since one item is normal
- **Tells real problems from chance.** A quiet day with 20 records can dip far more by chance than a busy day with 2,000. So the coverage drop, coverage shift and dependency checks flag a day only when the change is too large to be chance at that day's volume (a binomial test, or a beta-binomial one for coverage shifts), and the co-missing check uses a hypergeometric test. The coverage tests also allow for how few records a field's usual level rests on, so one missing record on a quiet event isn't flagged just because every earlier record had the field. Each is corrected for how many days and fields it checks, so a long audit doesn't pile up false alarms
- Every threshold (e.g. 99% coverage, a 10-point drop, the 7-day window, the chance level) is set in `settings.toml` or on the Setup page. Each run saves the settings it used, so tickets describe the rules that run applied, even if the settings change later

**AI tickets**
- Turns every check's results into problem descriptions and drafts a ticket for each with Claude. Claude must label any possible cause as unconfirmed and cannot calculate numbers. Days when many events drop together become one ticket. Required fields that pass the overall coverage check but dropped on some days get their own Coverage dips tickets, so a short outage on a well-covered field isn't hidden
- Flags any number or date in a draft that isn't in the check results (ignoring thousands separators), and checks that each draft's severity is High, Medium or Low. Examples:
  - An [earlier draft](https://github.com/mdeleon6/tracking-plan-auditor/blob/703d879/ai_drafts/draft_1.md) rounded 88.1% and 88.2% to "about 88%", and the check flagged it.
  - A [later draft](https://github.com/mdeleon6/tracking-plan-auditor/blob/53a7dd7/ai_drafts/draft_1.md) said daily coverage isn't available for "Nov 1 – Dec 8, 2020", working out Dec 8 and Dec 13 as the days either side of the flagged Dec 9–12 run. The dates are right, but they aren't in the results, so the check flagged them. Flagged drafts now go back to Claude to correct, and every sample draft in [`ai_drafts/`](ai_drafts/) passes the checks.
  - The check can't tell if a number is used in the wrong place or a statement is slightly off, so a person reviews every draft. For example, the same draft said daily coverage isn't available for "Dec 13, 2020 – Jan 31, 2021", but the results do include 3 days in that range (Dec 25, Dec 29 and Jan 24). The check flags Dec 13 only because that date isn't in the results; it can't tell that the statement itself is wrong, so only a reader catches it
- Takes the severity of missing-day and never-received tickets from the tracking plan, where the plan owner rates how serious it is if that event stops arriving. If Claude disagrees, it keeps the plan's rating and adds a next step asking the owner to review it
- Tells Claude what each event and field feeds (from `used_in` columns in the plan, e.g. checkout conversion rate by country, or revenue by product), so it judges severity from facts instead of guessing
- Labels flagged days from a holiday calendar in the plan, including where each holiday is observed, since the store sells internationally. Claude treats holidays as context, not a cause

**App**
- A Streamlit app with three pages. Setup picks the data source and shows only its settings (the GA4 table and billing project, or the DuckDB file), sets the plan folder, dates and check thresholds (the dates end on or before the last fully listed day: 4 days before today by default, since GA4 can update a day's table for up to 72 hours after it ends), and replaces tracking plan files after running the same file checks the audit runs on them. A new database file or plan folder is checked before it is saved, including whether the plan's field locations suit the source. The checks that need BigQuery (the export's columns), or another file when a single plan file is replaced (dependencies against `events.csv`), run when the audit starts, before any data is scanned. Results shows every check in tabs. Tickets drafts one ticket at a time with Claude, sends a draft back to Claude to correct (up to twice, or once if the correction leaves the same problems) when it has numbers or dates that aren't in the check results, dates not written in full as the check results write them (Nov 1, 2020), or no readable severity (text copied word for word from the check results, like a holiday's name, always passes). If no correction passes, it keeps the draft with the fewest problems, flagged. It shows the severity and those number and date checks above each draft, and downloads it as Markdown. Each draft is a paid API call, so nothing is drafted until you ask. The live demo shows a saved run and saved drafts, so it needs no BigQuery login or API key

**Planned**
- A step-by-step guide for running the audit on your own GA4 export and tracking plan

## How well it works
- **Sample shop:** the full audit finds all 9 planted bugs, plus the knock-on findings the [answer key](samples/README.md#expected-findings-the-answer-key) lists, and nothing else. A test (`tests/test_shop_audit.py`) runs this on every change, so a new false alarm or a missed bug fails the tests.
- **Low-volume check:** tested by planting drops in real GA4 daily counts (9 per size, 3 healthy events). It caught every drop of 70% or more, 2 of 9 at 55%, and none at 40% or below. Small test; low-volume events are noisier.

## Try it on the sample shop
```
pip install -r requirements.txt
python samples/make_shop_db.py
```
Then run `streamlit run streamlit_app.py`, choose DuckDB on the Setup page and save: each source keeps its own plan folder and dates, and DuckDB's start on the shop's (`samples/shop_plan`, Jan 1 to Mar 31, 2026). Or set `source = "duckdb"` in `settings.toml` and run `python run_checks.py` for a summary in the terminal. Compare what it finds with the [answer key](samples/README.md#expected-findings-the-answer-key). Drafting tickets needs an `ANTHROPIC_API_KEY` environment variable. The app keeps each run and its ticket drafts in its own file in `last_runs/` (not committed), so a browser refresh or a restart doesn't lose them, and two browser tabs never overwrite each other's runs. While an audit runs, Setup can't save settings or plan files, in any tab, so a run never reads a mix of old and new (if the app folder can't be written, the audit still runs, and only saving the run fails, with a warning); a change made outside the app during a run is caught when it ends, and that run is shown once but never kept. An audit doesn't start when the settings, plan files or data can't be checked (e.g. BigQuery doesn't answer), as its run could never be kept; if they can't be checked as it ends, the run stays on the page and is saved once they can be and still match, or dropped if they changed, as it may have read a mix of old and new. A run the app couldn't save (e.g. another tab was saving) is never lost: the tab keeps it, saves it once it can, and shows it again whenever its settings, plan files and data match. When two tabs draft the same problem, the newer draft is kept. A page shows the newest run made with the current settings, plan files and data (the DuckDB database, or when each GA4 export table in the dates last changed, read from table metadata without scanning data, at most once a minute; when BigQuery can't be reached a page gives up within about 20 seconds, so none hangs, while a run waits as its queries do): when those change (including outside the app) or can't be read, the run isn't shown, and it comes back if they change back or can be read again (e.g. switching the source and back). Drafts are filed by the exact text of their problem, so a new run with the same settings keeps the drafts for problems it finds again. A run that fails keeps the last one. The newest run for each set of settings is kept, up to 10.

## Repo layout
- `queries/manual/`: the SQL from the manual audit, fixed to the GA4 sample so the findings can be reproduced. 07 is missing because it became the field coverage check and moved to `queries/checks/`
- `queries/checks/`: the SQL the BigQuery checks run. Reads the table and date range from `settings.toml`
- `findings/`: audit tickets and supporting results
- `tracking_plan/`: the GA4 plan the data is checked against
- `samples/`: builds the sample shop database, with its tracking plan and answer key
- `settings.toml`: which data source to audit, the table or database, each source's plan folder and dates, the check thresholds, and the project billed for BigQuery queries
- `settings.py`: reads and writes `settings.toml`
- `checks.py`: the checks, as pure functions with no database code
- `run_checks.py`: runs the checks on BigQuery, or passes to `run_duck.py` when the source is DuckDB
- `run_duck.py`: runs the checks on DuckDB
- `duck.py`: the DuckDB counts, one query per event table
- `bq.py`: runs SQL files in BigQuery from Python
- `build_sql.py`: writes BigQuery SQL from the tracking plan (items coverage, daily coverage and co-missing counts), so new plan fields are checked without editing queries
- `plan.py`: reads the tracking plan files
- `describe.py`: turns check results into problem descriptions for Claude
- `ai_tickets.py`: drafts tickets with Claude, flags numbers and dates that aren't in the check results (and dates written any other way than the check results write them), and sends flagged drafts back to Claude to correct. `python ai_tickets.py` runs the audit and redrafts every sample ticket in `ai_drafts/`; with `--saved`, it drafts from the saved run in `demo/` instead, with no BigQuery query
- `ai_drafts/`: sample tickets drafted by Claude from real check results
- `streamlit_app.py`: starts the app and its sidebar
- `app_pages/`: the Setup, Results and Tickets pages
- `last_run.py`: keeps each run and its drafts in its own file between app sessions
- `demo/`: the saved GA4 run the live demo shows
- `.streamlit/config.toml`: the app's theme
- `planted_bugs.py`: tests the low-volume check against bugs planted on purpose
- `tests/`: pytest tests, including the full audit on the sample shop. Run with `python -m pytest`
- `pyproject.toml`: the lint rules. Install the dev tools with `pip install -r requirements-dev.txt`, then run `ruff check .` and `ruff format .`

## Tech
SQL (BigQuery, DuckDB), GA4, Python (pandas, SciPy), pytest, Claude API, Streamlit

## Built with Claude Code
I wrote the code. I used [Claude Code](https://claude.com/claude-code) as a pair programmer: it assisted me through each step, checked my code, and ran code reviews that I then fixed.
