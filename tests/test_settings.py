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

    assert tomllib.loads(settings.settings_text(values)) == values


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
