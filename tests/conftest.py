"""Fixtures shared by every test module."""

import pytest
from fakes import FakeClock


@pytest.fixture(autouse=True)
def no_debug_seconds(monkeypatch):
    monkeypatch.delenv("POMODORO_DEBUG_SECONDS", raising=False)


@pytest.fixture
def ini_path(tmp_path):
    return tmp_path / "settings.ini"


@pytest.fixture
def clock():
    return FakeClock()
