"""Shared test setup."""

import pytest

import last_run


@pytest.fixture(autouse=True)
def keep_last_run_in_tmp(tmp_path, monkeypatch):
    """Keep the runs each test saves (or deletes) out of the real last_runs folder."""
    monkeypatch.setattr(last_run, "RUNS", tmp_path / "last_runs")
