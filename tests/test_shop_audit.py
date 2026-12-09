"""Build the shop sample and check the audit finds every planted bug and nothing else (see samples/README.md)."""

from pathlib import Path

import pytest

import plan
import run_duck
from ai_tickets import describe_all
from checks import check_saved_results
from samples import make_shop_db
from settings import DEFAULTS

ROOT = Path(__file__).parent.parent


@pytest.fixture(scope="module")
def results(tmp_path_factory):
    """Build the shop database in a temporary folder and run every check on it once."""
    database = tmp_path_factory.mktemp("shop") / "shop.duckdb"
    settings = DEFAULTS | {
        "database": str(database),
        "start_date": "20260101",
        "end_date": "20260331",
        "min_records_per_day": 1,
    }
    with pytest.MonkeyPatch.context() as patch:
        patch.setattr(make_shop_db, "DB_PATH", database)
        patch.setattr(run_duck, "load_settings", lambda: settings)
        patch.setattr(plan, "PLAN_DIR", ROOT / "samples" / "shop_plan")
        make_shop_db.build_db(seed=1)
        yield run_duck.run_all_checks_duckdb()


def test_events(results):
    assert results["events"] == {
        "missing_in_data": {"refund"},
        "not_in_plan": {"debug_click"},
        "deprecated_still_firing": {"checkout_progress"},
    }


def test_missing_days(results):
    assert results["missing_days"] == {"purchase": {"20260210", "20260211", "20260212"}}


def test_low_days(results):
    low = results["low_days"]
    assert list(zip(low["event_name"], low["event_date"], strict=True)) == [("add_to_cart", "20260304")]


def test_field_gaps(results):
    gaps = results["field_gaps"]
    rates = dict(zip(gaps["field_name"], gaps["coverage_rate"].round(3), strict=True))
    assert rates == {"transaction_id": 0.968, "value": 0.952, "currency": 0.952, "shipping_tier": 0.903}


def test_coverage_drops(results):
    drops = results["coverage_drops"]
    week = ["20260223", "20260224", "20260225", "20260226", "20260227", "20260228", "20260301"]
    assert set(drops["field_name"]) == {"transaction_id"}
    assert list(drops["event_date"]) == week


def test_co_missing(results):
    pairs = results["co_missing"]
    assert list(zip(pairs["field_a"], pairs["field_b"], pairs["missing_both"], strict=True)) == [
        ("value", "currency", 179)
    ]


def test_dependency_breaks(results):
    breaks = results["dependency_breaks"]
    assert list(zip(breaks["event_name"], breaks["event_date"], strict=True)) == [
        ("add_payment_info", "20260120"),
        ("add_payment_info", "20260121"),
        ("begin_checkout", "20260304"),
    ]


def test_no_type_mismatches(results):
    assert results["type_mismatches"].empty


def test_product_counts_marked_as_not_run(results):
    assert "repeated_item_counts" in results["not_run"]


def test_coverage_shifts(results):
    shifts = results["coverage_shifts"]
    assert set(shifts["field_name"]) == {"transaction_id"}
    assert list(shifts["event_date"]) == ["20260223", "20260224", "20260225", "20260226"]


def test_settings_saved_with_results(results):
    assert results["settings"]["min_coverage"] == 0.99


def test_checks_and_descriptions_use_the_thresholds_in_settings(results, monkeypatch):
    monkeypatch.setattr(run_duck, "load_settings", lambda: results["settings"] | {"min_coverage": 0.95})

    looser = run_duck.run_all_checks_duckdb()
    text = "\n".join(describe_all(looser)["field_gaps"])

    assert list(looser["field_gaps"]["field_name"]) == ["shipping_tier"]
    assert "below 0.95" in text


def test_a_new_run_has_every_table_and_column_the_app_reads(results):
    check_saved_results(results)
