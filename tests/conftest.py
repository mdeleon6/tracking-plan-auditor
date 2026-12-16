"""Shared test setup."""

import pytest

import last_run


@pytest.fixture(autouse=True)
def keep_last_run_in_tmp(tmp_path, monkeypatch):
    """Keep the runs each test saves (or deletes) out of the real last_runs folder."""
    monkeypatch.setattr(last_run, "RUNS", tmp_path / "last_runs")


@pytest.fixture(autouse=True)
def unchanging_export_tables(monkeypatch):
    """Answer for the GA4 export tables' last change without asking BigQuery: tests never query it. The tables never
    change unless a test says so."""
    monkeypatch.setattr(last_run, "bigquery_data_version", lambda saved, fresh: "the export tables, unchanged")
