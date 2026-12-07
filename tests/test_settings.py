import bq
import plan


def test_old_settings_file_gets_defaults_for_newer_settings(tmp_path, monkeypatch):
    old = tmp_path / "settings.toml"
    old.write_text('table = "t"\nstart_date = "20201101"\nend_date = "20210131"\nbilling_project = "p"\n')
    monkeypatch.setattr(bq, "SETTINGS_PATH", old)

    settings = bq.load_settings()

    assert settings["plan_dir"] == "tracking_plan"
    assert settings["source"] == "bigquery"
    assert settings["table"] == "t"


def test_plan_folder_can_be_overridden(tmp_path, monkeypatch):
    monkeypatch.setattr(plan, "PLAN_DIR", tmp_path)

    assert plan.plan_dir() == tmp_path
