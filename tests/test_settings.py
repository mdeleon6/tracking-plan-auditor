import tomllib

import pytest

import plan
import settings


def test_old_settings_file_gets_defaults_for_newer_settings(tmp_path, monkeypatch):
    old = tmp_path / "settings.toml"
    old.write_text('table = "t"\nstart_date = "20201101"\nend_date = "20210131"\nbilling_project = "p"\n')
    monkeypatch.setattr(settings, "SETTINGS_PATH", old)

    loaded = settings.load_settings()

    assert loaded["plan_dir"] == "tracking_plan"
    assert loaded["source"] == "bigquery"
    assert loaded["table"] == "t"


def test_saved_settings_read_back_unchanged_with_windows_paths_and_quotes():
    values = settings.DEFAULTS | {
        "billing_project": "p",
        "table": 'project.dataset."events_*"',
        "start_date": "20201101",
        "end_date": "20210131",
        "database": r"C:\data\shop.duckdb",
    }

    loaded = tomllib.loads(settings.settings_text(values))

    assert {key: loaded[key] for key in ("billing_project", "table", "database")} == {
        key: values[key] for key in ("billing_project", "table", "database")
    }
    assert (loaded["bigquery_start_date"], loaded["bigquery_end_date"]) == ("20201101", "20210131")


def test_each_source_keeps_its_own_plan_folder_and_dates(tmp_path, monkeypatch):
    saved = tmp_path / "settings.toml"
    monkeypatch.setattr(settings, "SETTINGS_PATH", saved)
    values = settings.DEFAULTS | {
        "billing_project": "p",
        "table": "t",
        "start_date": "20201101",
        "end_date": "20210131",
    }
    saved.write_text(settings.settings_text(values), encoding="utf-8")

    bigquery = settings.load_settings()
    saved.write_text(settings.settings_text(bigquery | {"source": "duckdb"}), encoding="utf-8")
    duckdb = settings.load_settings()

    assert (bigquery["plan_dir"], bigquery["start_date"], bigquery["end_date"]) == (
        "tracking_plan",
        "20201101",
        "20210131",
    )
    # Switching source brings the sample shop's plan and dates the first time.
    assert (duckdb["plan_dir"], duckdb["start_date"], duckdb["end_date"]) == (
        "samples/shop_plan",
        "20260101",
        "20260331",
    )
    # And the BigQuery ones are still there for switching back.
    assert duckdb["bigquery_plan_dir"] == "tracking_plan"


def test_an_older_settings_file_keeps_its_plan_and_dates_for_its_source(tmp_path, monkeypatch):
    old = tmp_path / "settings.toml"
    old.write_text(
        'source = "duckdb"\nplan_dir = "my_plan"\nstart_date = "20250101"\nend_date = "20250131"\n'
        'table = "t"\nbilling_project = "p"\n'
    )
    monkeypatch.setattr(settings, "SETTINGS_PATH", old)

    loaded = settings.load_settings()

    assert (loaded["plan_dir"], loaded["start_date"], loaded["end_date"]) == ("my_plan", "20250101", "20250131")
    assert loaded["bigquery_plan_dir"] == "tracking_plan"


def test_saving_the_repo_settings_reproduces_the_file():
    assert settings.settings_text(settings.load_settings()) == settings.SETTINGS_PATH.read_text(
        encoding="utf-8"
    ).replace("\r\n", "\n")


def test_plan_folder_follows_the_settings_file(tmp_path, monkeypatch):
    other = tmp_path / "settings.toml"
    other.write_text('plan_dir = "samples/shop_plan"\n')
    monkeypatch.setattr(settings, "SETTINGS_PATH", other)

    assert plan.plan_dir().parts[-2:] == ("samples", "shop_plan")


def test_plan_folder_can_be_overridden(tmp_path, monkeypatch):
    monkeypatch.setattr(plan, "PLAN_DIR", tmp_path)

    assert plan.plan_dir() == tmp_path


def test_changed_thresholds_save_and_read_back_rounded():
    values = settings.DEFAULTS | {
        "billing_project": "p",
        "table": "t",
        "start_date": "20201101",
        "end_date": "20210131",
        "alpha": 0.1 + 0.2,
        "shift_window_days": 14,
    }

    loaded = tomllib.loads(settings.settings_text(values))

    assert loaded["alpha"] == 0.3
    assert loaded["shift_window_days"] == 14


def test_unknown_source_stops_with_a_clear_message():
    values = settings.DEFAULTS | {"source": "DuckDB"}

    with pytest.raises(ValueError, match="bigquery or duckdb"):
        settings.check_thresholds(values)


@pytest.mark.parametrize(
    ("line", "problem"),
    [
        ("duckdb_end_date = 20260331", "duckdb_end_date in settings.toml must be a date written YYYYMMDD in quotes"),
        ('duckdb_end_date = "2026-03-31"', "not '2026-03-31'"),
        ('duckdb_end_date = "20260231"', "not '20260231'"),
        ('duckdb_end_date = "20251231"', "duckdb_start_date in settings.toml is after duckdb_end_date"),
    ],
)
def test_a_badly_written_date_stops_with_a_clear_message(tmp_path, monkeypatch, line, problem):
    bad = tmp_path / "settings.toml"
    text = settings.SETTINGS_PATH.read_text(encoding="utf-8")
    bad.write_text(text.replace('duckdb_end_date = "20260331"', line), encoding="utf-8")
    monkeypatch.setattr(settings, "SETTINGS_PATH", bad)

    with pytest.raises(ValueError, match=problem):
        settings.load_settings()


def test_an_older_duckdb_settings_file_without_a_plan_folder_keeps_tracking_plan(tmp_path, monkeypatch):
    old = tmp_path / "settings.toml"
    old.write_text(
        'source = "duckdb"\nstart_date = "20260101"\nend_date = "20260331"\ntable = "t"\nbilling_project = "p"\n'
    )
    monkeypatch.setattr(settings, "SETTINGS_PATH", old)

    assert settings.load_settings()["plan_dir"] == "tracking_plan"


def test_a_bad_date_in_an_older_settings_file_names_the_line_it_has(tmp_path, monkeypatch):
    old = tmp_path / "settings.toml"
    old.write_text('start_date = 20201101\nend_date = "20210131"\ntable = "t"\nbilling_project = "p"\n')
    monkeypatch.setattr(settings, "SETTINGS_PATH", old)

    with pytest.raises(ValueError, match=r"^start_date in settings\.toml must be a date"):
        settings.load_settings()


@pytest.mark.parametrize(
    ("text", "problem"),
    [
        ('database = 2026\nsource = "duckdb"\n', r"^database in settings\.toml must be text in quotes, not 2026\."),
        ("plan_dir = 1\n", r"^plan_dir in settings\.toml must be text in quotes, not 1\."),
        ('duckdb_plan_dir = 1\nbigquery_plan_dir = "tracking_plan"\n', r"^duckdb_plan_dir in settings\.toml must be"),
        ('source = ["duckdb"]\n', r"^source in settings\.toml must be bigquery or duckdb"),
    ],
)
def test_a_text_setting_written_as_a_number_stops_with_a_clear_message(tmp_path, monkeypatch, text, problem):
    bad = tmp_path / "settings.toml"
    bad.write_text(text + 'table = "t"\nbilling_project = "p"\n', encoding="utf-8")
    monkeypatch.setattr(settings, "SETTINGS_PATH", bad)

    with pytest.raises(ValueError, match=problem):
        settings.load_settings()


@pytest.mark.parametrize("value", ["0", "-1", "366", "1000000000", "1.5", '"4"', "true"])
def test_last_complete_days_ago_must_be_a_whole_number_from_1_to_365(tmp_path, monkeypatch, value):
    bad = tmp_path / "settings.toml"
    text = settings.SETTINGS_PATH.read_text(encoding="utf-8")
    bad.write_text(text.replace("last_complete_days_ago = 4", f"last_complete_days_ago = {value}"), encoding="utf-8")
    monkeypatch.setattr(settings, "SETTINGS_PATH", bad)

    with pytest.raises(
        ValueError, match=r"^last_complete_days_ago in settings.toml must be a whole number from 1 to 365"
    ):
        settings.load_settings()


def test_an_older_settings_file_without_either_day_setting_gets_4_days_ago():
    values = settings.checked_settings(
        {"table": "t", "billing_project": "p", "start_date": "20201101", "end_date": "20210131"}
    )

    assert values["last_complete_days_ago"] == 4


@pytest.mark.parametrize(("loading_days", "days_ago"), [(0, 1), (3, 4), (364, 365)])
def test_an_older_settings_files_loading_days_count_one_day_further_back(loading_days, days_ago):
    # BigQuery, whose sample dates end long enough ago for any loading_days.
    values = settings.checked_settings({"loading_days": loading_days})

    assert values["last_complete_days_ago"] == days_ago
    assert "loading_days" not in values


@pytest.mark.parametrize("value", [-1, 365, True, 1.5, "3"])
def test_an_older_settings_files_loading_days_must_be_a_whole_number_from_0_to_364(value):
    with pytest.raises(ValueError, match=r"^loading_days in settings.toml must be a whole number from 0 to 364"):
        settings.checked_settings({"source": "duckdb", "loading_days": value})


def test_loading_days_next_to_last_complete_days_ago_stops_with_a_clear_message():
    with pytest.raises(
        ValueError,
        match=r"^settings.toml has both loading_days and last_complete_days_ago: keep only last_complete_days_ago\.$",
    ):
        settings.checked_settings({"source": "duckdb", "loading_days": 3, "last_complete_days_ago": 4})


def test_the_last_complete_day_is_that_many_days_before_today():
    from datetime import date, timedelta

    assert settings.latest_end_date(1) == date.today() - timedelta(days=1)
    assert settings.latest_end_date(365) == date.today() - timedelta(days=365)


def test_dates_ending_after_the_last_fully_listed_day_still_load(tmp_path, monkeypatch):
    # Every page, Setup included, reads the settings, so Setup must still open to move the dates back.
    late = tmp_path / "settings.toml"
    text = settings.SETTINGS_PATH.read_text(encoding="utf-8")
    late.write_text(text.replace('bigquery_end_date = "20210131"', 'bigquery_end_date = "29991231"'), encoding="utf-8")
    monkeypatch.setattr(settings, "SETTINGS_PATH", late)

    assert settings.load_settings()["end_date"] == "29991231"


def test_saving_dates_that_end_after_the_last_fully_listed_day_stops_with_a_clear_message():
    text = settings.SETTINGS_PATH.read_text(encoding="utf-8")

    with pytest.raises(
        ValueError,
        match=r"^The BigQuery dates to audit end on Dec 31, 2999, after .*, the last fully listed day: later days' data "
        r"may still be loading, .* In Setup, pick an earlier end date",
    ):
        settings.check_settings_text(text.replace('bigquery_end_date = "20210131"', 'bigquery_end_date = "29991231"'))


def test_an_older_settings_file_whose_end_date_is_still_loading_opens():
    # From before the last fully listed day existed, so it gets the default 4 days, which its end date is within.
    from datetime import date, timedelta

    yesterday = f"{date.today() - timedelta(days=1):%Y%m%d}"

    values = settings.checked_settings({"source": "duckdb", "start_date": "20260101", "end_date": yesterday})

    assert values["duckdb_end_date"] == yesterday


def test_the_other_sources_end_date_may_be_within_the_loading_days(tmp_path, monkeypatch):
    # Setup shows only the picked source's dates, so the other's can't block loading or saving.
    other = tmp_path / "settings.toml"
    text = settings.SETTINGS_PATH.read_text(encoding="utf-8")
    other.write_text(text.replace('duckdb_end_date = "20260331"', 'duckdb_end_date = "29991231"'), encoding="utf-8")
    monkeypatch.setattr(settings, "SETTINGS_PATH", other)

    assert settings.load_settings()["duckdb_end_date"] == "29991231"


def test_a_plain_name_is_only_given_to_the_saved_sources_settings():
    written = {"source", "start_date", "end_date"}

    assert settings.written_name("bigquery_end_date", written, "bigquery") == "end_date"
    assert settings.written_name("duckdb_end_date", written, "bigquery") == "duckdb_end_date"


@pytest.mark.parametrize("key", ["plan_dir", "start_date", "end_date"])
def test_a_plain_setting_next_to_per_source_ones_stops_with_a_clear_message(tmp_path, monkeypatch, key):
    # Such a file reads only the per-source settings, so the plain line would be silently ignored.
    bad = tmp_path / "settings.toml"
    text = settings.SETTINGS_PATH.read_text(encoding="utf-8")
    bad.write_text(f'{key} = "20201101"\n' + text, encoding="utf-8")
    monkeypatch.setattr(settings, "SETTINGS_PATH", bad)

    with pytest.raises(
        ValueError, match=rf"^{key} in settings.toml is no longer read: write it as bigquery_{key} or duckdb_{key}"
    ):
        settings.load_settings()


def test_a_duckdb_settings_file_without_a_table_or_billing_project_loads():
    values = settings.checked_settings({"source": "duckdb"})

    assert (values["table"], values["billing_project"]) == ("", "")
