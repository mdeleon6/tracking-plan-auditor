"""Build a made-up shop database, one table per event, with planted tracking bugs."""

from datetime import date, timedelta
from pathlib import Path

import duckdb
import numpy as np
import pandas as pd

DB_PATH = Path(__file__).parent / "shop.duckdb"
START = date(2026, 1, 1)
DAYS = 90

# Typical events per day before any bugs are planted.
BASE_VOLUME = {
    "session_start": 800,
    "page_view": 2400,
    "view_item": 600,
    "add_to_cart": 160,
    "begin_checkout": 80,
    "add_payment_info": 60,
    "purchase": 40,
    "checkout_progress": 20,
    "debug_click": 10,
}


PAGES = ["/", "/shop", "/product", "/cart", "/checkout"]
PRODUCTS = ["P100", "P200", "P300", "P400", "P500"]
# Planted bugs: the audit should find these and nothing else.
MISSING_PURCHASE_DAYS = [date(2026, 2, 10), date(2026, 2, 11), date(2026, 2, 12)]
LOW_CART_DAY = date(2026, 3, 4)
EMPTY_ID_WEEK = [date(2026, 2, 23) + timedelta(days=i) for i in range(7)]
DOUBLE_PAYMENT_DAYS = [date(2026, 1, 20), date(2026, 1, 21)]


def sample_dates() -> list[date]:
    """Return every date in the sample, from START for DAYS days."""
    return [START + timedelta(days=i) for i in range(DAYS)]


def daily_counts(rng: np.random.Generator) -> pd.DataFrame:
    """Return how many times each event fires on each day: weekends 30% busier, plus or minus 10% noise."""
    rows = []
    for day in sample_dates():
        weekend_boost = 1.3 if day.weekday() >= 5 else 1.0
        for event, base in BASE_VOLUME.items():
            count = int(base * weekend_boost * rng.uniform(0.9, 1.1))
            rows.append({"event_date": day, "event_name": event, "event_count": count})
    return pd.DataFrame(rows)


def event_rows(counts: pd.DataFrame, event: str, rng: np.random.Generator) -> pd.DataFrame:
    """Return one row per time the event fired, with its date and a made-up user."""
    one_event = counts[counts["event_name"] == event]
    dates = one_event["event_date"].repeat(one_event["event_count"])
    return pd.DataFrame(
        {
            "event_date": dates.to_numpy(),
            "user_id": rng.integers(1, 5000, size=len(dates)),
        }
    )


def add_purchase_fields(rows: pd.DataFrame, rng: np.random.Generator) -> pd.DataFrame:
    """Fill in the purchase fields: a unique transaction id, order value, currency and shipping tier."""
    result = rows.copy()
    result["transaction_id"] = [f"T{n:06d}" for n in range(len(result))]
    result["value"] = rng.uniform(10, 300, size=len(result)).round(2)
    result["currency"] = "CAD"
    result["shipping_tier"] = rng.choice(["standard", "express"], size=len(result))
    return result


def add_page_fields(rows: pd.DataFrame, rng: np.random.Generator) -> pd.DataFrame:
    """Fill in the page_view field: which page was viewed."""
    result = rows.copy()
    result["page_location"] = rng.choice(PAGES, size=len(result))
    return result


def add_item_fields(rows: pd.DataFrame, rng: np.random.Generator) -> pd.DataFrame:
    """Fill in the product fields shared by view_item and add_to_cart: product id and price."""
    result = rows.copy()
    result["item_id"] = rng.choice(PRODUCTS, size=len(result))
    result["price"] = rng.uniform(5, 150, size=len(result)).round(2)
    return result


FIELD_BUILDERS = {
    "page_view": add_page_fields,
    "view_item": add_item_fields,
    "add_to_cart": add_item_fields,
    "purchase": add_purchase_fields,
}


def clean_tables(rng: np.random.Generator) -> dict[str, pd.DataFrame]:
    """Build every event table with no bugs yet: one row per firing, plus that event's fields."""
    counts = daily_counts(rng)
    tables = {}
    for event in BASE_VOLUME:
        rows = event_rows(counts, event, rng)
        if event in FIELD_BUILDERS:
            rows = FIELD_BUILDERS[event](rows, rng)
        tables[event] = rows
    return tables


def remove_days(rows: pd.DataFrame, days: list[date]) -> pd.DataFrame:
    """Delete every row on the given days, as if tracking was down."""
    return rows[~rows["event_date"].isin(days)]


def keep_share(rows: pd.DataFrame, day: date, share: float, rng: np.random.Generator) -> pd.DataFrame:
    """Keep only a share of the rows on one day, as if most firings were lost."""
    on_day = rows["event_date"] == day
    keep = ~on_day | (rng.random(len(rows)) < share)
    return rows[keep]


def blank_fields(
    rows: pd.DataFrame, fields: list[str], share: float, rng: np.random.Generator, days: list[date] | None = None
) -> pd.DataFrame:
    """Empty the given fields on a random share of rows (the same rows for every field), optionally only on some days."""
    result = rows.copy()
    in_days = result["event_date"].isin(days) if days else pd.Series(True, index=result.index)
    hit = in_days & (rng.random(len(result)) < share)
    result.loc[hit, fields] = None
    return result


def double_days(rows: pd.DataFrame, days: list[date]) -> pd.DataFrame:
    """Copy every row on the given days, as if the event fired twice each time."""
    extra = rows[rows["event_date"].isin(days)]
    return pd.concat([rows, extra], ignore_index=True)


def plant_bugs(tables: dict[str, pd.DataFrame], rng: np.random.Generator) -> dict[str, pd.DataFrame]:
    """Plant the known tracking bugs in the clean tables."""
    tables = dict(tables)
    tables["purchase"] = remove_days(tables["purchase"], MISSING_PURCHASE_DAYS)
    tables["add_to_cart"] = keep_share(tables["add_to_cart"], LOW_CART_DAY, 0.3, rng)
    tables["purchase"] = blank_fields(tables["purchase"], ["transaction_id"], 0.4, rng, EMPTY_ID_WEEK)
    tables["purchase"] = blank_fields(tables["purchase"], ["shipping_tier"], 0.1, rng)
    tables["purchase"] = blank_fields(tables["purchase"], ["value", "currency"], 0.05, rng)
    tables["add_payment_info"] = double_days(tables["add_payment_info"], DOUBLE_PAYMENT_DAYS)
    return tables


def build_db(seed: int = 1) -> None:
    """Write the shop database: one DuckDB table per event, with the bugs planted."""
    rng = np.random.default_rng(seed)
    tables = plant_bugs(clean_tables(rng), rng)
    DB_PATH.unlink(missing_ok=True)
    with duckdb.connect(str(DB_PATH)) as con:
        for event, rows in tables.items():
            con.register("rows_df", rows)
            con.execute(f"CREATE TABLE {event} AS SELECT * FROM rows_df")
            con.unregister("rows_df")


if __name__ == "__main__":
    build_db()
    print("Wrote", DB_PATH)
