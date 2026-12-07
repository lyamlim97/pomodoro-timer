import pytest

from pomodoro.core.phases import Durations
from pomodoro.core.settings import AppSettings, GoogleSettings, SoundSettings, TimerSettings
from pomodoro.services.settings_service import SettingsService


@pytest.fixture
def ini_path(tmp_path):
    return tmp_path / "settings.ini"


def _round_trip(ini_path, settings: AppSettings) -> AppSettings:
    SettingsService(ini_path).save(settings)
    return SettingsService(ini_path).load()


def test_defaults_when_file_missing(ini_path):
    loaded = SettingsService(ini_path).load()
    assert len(loaded.timers) == 1
    timer = loaded.timers[0]
    assert timer == TimerSettings(id=timer.id)
    assert loaded.selected_id == timer.id
    assert loaded.sound == SoundSettings()


def test_round_trip_multiple_timers(ini_path):
    work = TimerSettings(
        id="a",
        name="Work",
        work_min=50,
        short_break_min=10,
        long_break_min=30,
        sessions_before_long_break=3,
        auto_start_breaks=True,
        auto_start_work=True,
        alarm_sound="digital",
    )
    study = TimerSettings(id="b", name="Study", group="School", alarm_sound="chime")
    settings = AppSettings(
        timers=(work, study), selected_id="b", sound=SoundSettings(enabled=False, volume=35)
    )
    assert _round_trip(ini_path, settings) == settings


def test_saving_fewer_timers_drops_the_rest(ini_path):
    three = AppSettings(timers=tuple(TimerSettings(id=i, name=i) for i in "abc"), selected_id="a")
    SettingsService(ini_path).save(three)
    one = AppSettings(timers=(TimerSettings(id="a", name="a"),), selected_id="a")
    assert _round_trip(ini_path, one).timers == one.timers


def test_legacy_single_timer_file_is_migrated(ini_path):
    ini_path.write_text(
        "[General]\nwork_min=50\nauto_start_breaks=true\nalarm_sound=chime\n"
        "sound_enabled=false\nvolume=35\n"
    )
    loaded = SettingsService(ini_path).load()
    assert len(loaded.timers) == 1
    timer = loaded.timers[0]
    assert (timer.name, timer.work_min, timer.auto_start_breaks, timer.alarm_sound) == (
        "Pomodoro",
        50,
        True,
        "chime",
    )
    assert loaded.sound == SoundSettings(enabled=False, volume=35)


def test_saving_removes_legacy_keys(ini_path):
    ini_path.write_text("[General]\nwork_min=50\n")
    service = SettingsService(ini_path)
    service.save(service.load())
    assert "work_min=50" not in ini_path.read_text().split("[timers]")[0]
    assert SettingsService(ini_path).load().timers[0].work_min == 50


def test_no_timers_round_trip(ini_path):
    SettingsService(ini_path).save(AppSettings.default())
    empty = AppSettings(sound=SoundSettings(volume=30))
    loaded = _round_trip(ini_path, empty)
    assert loaded.timers == ()
    assert loaded.selected_id is None
    assert loaded.sound == empty.sound


def test_duplicate_and_missing_ids_are_dropped(ini_path):
    ini_path.write_text(
        "[timers]\nsize=4\n"
        "1\\id=a\n1\\name=First\n"
        "2\\id=a\n2\\name=Duplicate\n"
        "3\\name=NoId\n"
        "4\\id=b\n4\\name=Second\n"
    )
    loaded = SettingsService(ini_path).load()
    assert [(t.id, t.name) for t in loaded.timers] == [("a", "First"), ("b", "Second")]


def test_unknown_selected_timer_selects_first(ini_path):
    settings = AppSettings(timers=(TimerSettings(id="a"),), selected_id="a")
    SettingsService(ini_path).save(settings)
    text = ini_path.read_text().replace("selected_timer=a", "selected_timer=zzz")
    ini_path.write_text(text)
    assert SettingsService(ini_path).load().selected_id == "a"


def test_invalid_values_fall_back_to_defaults(ini_path):
    ini_path.write_text("[General]\nwork_min=abc\nauto_start_breaks=maybe\n")
    loaded = SettingsService(ini_path).load().timers[0]
    assert loaded.work_min == TimerSettings().work_min
    assert loaded.auto_start_breaks is False


def test_out_of_range_values_are_clamped(ini_path):
    ini_path.write_text(
        "[General]\nvolume=250\n"
        "[timers]\nsize=1\n1\\id=a\n1\\name=\n1\\work_min=999\n1\\short_break_min=0\n"
        "1\\sessions_before_long_break=50\n1\\alarm_sound=klaxon\n"
    )
    loaded = SettingsService(ini_path).load()
    timer = loaded.timers[0]
    assert timer.work_min == 120
    assert timer.short_break_min == 1
    assert timer.sessions_before_long_break == 10
    assert timer.alarm_sound == "bell"
    assert timer.name == "Pomodoro"
    assert loaded.sound.volume == 100


def test_to_durations():
    durations = TimerSettings(work_min=2, short_break_min=1, long_break_min=3).to_durations()
    assert durations == Durations(work_s=120, short_break_s=60, long_break_s=180)


def test_all_invalid_timers_load_as_no_timers(ini_path):
    ini_path.write_text("[timers]\nsize=1\n1\\name=NoId\n")
    loaded = SettingsService(ini_path).load()
    assert loaded.timers == ()
    assert loaded.selected_id is None


def test_round_trip_google_timer_and_settings(ini_path):
    google = TimerSettings(
        id="g",
        name="Report",
        google_task_id="t1",
        google_list_id="L1",
        google_list_title="Work",
        due="2026-12-05",
        work_min=45,
    )
    settings = AppSettings(
        timers=(TimerSettings(id="a", done=True), google),
        selected_id="g",
        show_done=True,
        google=GoogleSettings(sync_interval_min=30, show_completed=True),
    )
    loaded = _round_trip(ini_path, settings)
    assert loaded.timers == settings.timers
    assert loaded.timers[0].google_task_id is None
    assert loaded.timers[0].done
    assert loaded.show_done
    assert loaded.google == GoogleSettings(sync_interval_min=30, show_completed=True)


def test_google_settings_default_and_clamped(ini_path):
    assert SettingsService(ini_path).load().google == GoogleSettings()
    ini_path.write_text("[General]\ngoogle_sync_interval_min=9999\n")
    assert SettingsService(ini_path).load().google.sync_interval_min == 240


def test_window_geometry_round_trip(ini_path):
    assert SettingsService(ini_path).load().window_geometry == ""
    settings = AppSettings(timers=(TimerSettings(id="a"),), window_geometry="AdnQywADAAA=")
    assert _round_trip(ini_path, settings).window_geometry == "AdnQywADAAA="


def test_round_trip_task_settings(ini_path):
    own = TimerSettings(id="t1", work_min=40, auto_start_work=True, alarm_sound="digital")
    settings = AppSettings(
        timers=(TimerSettings(id="a"),), selected_id="a", task_settings={"t1": own}
    )
    assert _round_trip(ini_path, settings).task_settings == {"t1": own}


def test_saving_fewer_task_settings_drops_the_rest(ini_path):
    two = {i: TimerSettings(id=i, work_min=40) for i in ("t1", "t2")}
    SettingsService(ini_path).save(AppSettings(task_settings=two))
    one = {"t2": two["t2"]}
    assert _round_trip(ini_path, AppSettings(task_settings=one)).task_settings == one


def test_file_without_task_settings_loads_empty(ini_path):
    SettingsService(ini_path).save(AppSettings(timers=(TimerSettings(id="a"),), selected_id="a"))
    text = ini_path.read_text()
    assert "google_task_settings" in text
    kept = (line for line in text.splitlines() if "google_task" not in line)
    ini_path.write_text("\n".join(kept))
    assert SettingsService(ini_path).load().task_settings == {}


def test_bad_task_settings_are_clamped_and_blank_ids_skipped(ini_path):
    lines = [
        "[google_task_settings]",
        "size=3",
        r"1\google_task_id=t1",
        r"1\work_min=999",
        r"1\alarm_sound=nope",
        r"1\auto_start_work=maybe",
        r"2\google_task_id=",
        r"2\work_min=40",
        r"3\google_task_id=t1",
        r"3\work_min=50",
    ]
    ini_path.write_text("\n".join(lines) + "\n")
    loaded = SettingsService(ini_path).load().task_settings
    assert list(loaded) == ["t1"]
    own = loaded["t1"]
    assert (own.work_min, own.alarm_sound, own.auto_start_work) == (120, "bell", False)
