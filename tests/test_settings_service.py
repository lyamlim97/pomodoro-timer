import pytest

from pomodoro.core.phases import Durations
from pomodoro.core.settings import Settings
from pomodoro.services.settings_service import SettingsService


@pytest.fixture
def ini_path(tmp_path):
    return tmp_path / "settings.ini"


def test_defaults_when_file_missing(ini_path):
    assert SettingsService(ini_path).load() == Settings()


def test_round_trip(ini_path):
    settings = Settings(
        work_min=50,
        short_break_min=10,
        long_break_min=30,
        sessions_before_long_break=3,
        auto_start_breaks=True,
        auto_start_work=True,
    )
    SettingsService(ini_path).save(settings)
    assert SettingsService(ini_path).load() == settings


def test_invalid_values_fall_back_to_defaults(ini_path):
    ini_path.write_text("[General]\nwork_min=abc\nauto_start_breaks=maybe\n")
    loaded = SettingsService(ini_path).load()
    assert loaded.work_min == Settings().work_min
    assert loaded.auto_start_breaks is False


def test_out_of_range_values_are_clamped(ini_path):
    ini_path.write_text(
        "[General]\nwork_min=999\nshort_break_min=0\nsessions_before_long_break=50\n"
    )
    loaded = SettingsService(ini_path).load()
    assert loaded.work_min == 120
    assert loaded.short_break_min == 1
    assert loaded.sessions_before_long_break == 10


def test_to_durations():
    durations = Settings(work_min=2, short_break_min=1, long_break_min=3).to_durations()
    assert durations == Durations(work_s=120, short_break_s=60, long_break_s=180)


def test_sound_settings_round_trip(ini_path):
    settings = Settings(sound_enabled=False, volume=35, alarm_sound="digital")
    SettingsService(ini_path).save(settings)
    assert SettingsService(ini_path).load() == settings


def test_unknown_alarm_and_bad_volume_fall_back(ini_path):
    ini_path.write_text("[General]\nalarm_sound=klaxon\nvolume=250\n")
    loaded = SettingsService(ini_path).load()
    assert loaded.alarm_sound == "bell"
    assert loaded.volume == 100
