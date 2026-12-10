"""Shared test setup."""

import pytest

import last_run


@pytest.fixture(autouse=True)
def keep_last_run_in_tmp(tmp_path, monkeypatch):
    """Keep the saved run each test makes (or deletes) out of the real last_run.pkl."""
    monkeypatch.setattr(last_run, "LAST_RUN", tmp_path / "last_run.pkl")
