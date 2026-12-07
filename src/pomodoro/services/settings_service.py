from dataclasses import fields
from pathlib import Path

from PySide6.QtCore import QSettings

from pomodoro.core.settings import AppSettings, GoogleSettings, SoundSettings, TimerSettings

ORGANIZATION = "PomodoroTimer"
APPLICATION = "settings"
TIMERS_ARRAY = "timers"
SELECTED_KEY = "selected_timer"
SHOW_DONE_KEY = "show_done_timers"
GEOMETRY_KEY = "window_geometry"
SOUND_KEYS = {"enabled": "sound_enabled", "volume": "volume"}
GOOGLE_KEYS = {
    "sync_interval_min": "google_sync_interval_min",
    "show_completed": "google_show_completed",
}
# Single-timer files written before multiple timers existed keep these at the top level.
LEGACY_TIMER_KEYS = (
    "work_min",
    "short_break_min",
    "long_break_min",
    "sessions_before_long_break",
    "auto_start_breaks",
    "auto_start_work",
    "alarm_sound",
)


class SettingsService:
    """Loads and saves AppSettings as INI (default: %APPDATA%/PomodoroTimer/settings.ini)."""

    def __init__(self, path: Path | None = None) -> None:
        if path is None:
            self._qsettings = QSettings(
                QSettings.Format.IniFormat,
                QSettings.Scope.UserScope,
                ORGANIZATION,
                APPLICATION,
            )
        else:
            self._qsettings = QSettings(str(path), QSettings.Format.IniFormat)

    @property
    def file_path(self) -> str:
        return self._qsettings.fileName()

    def load(self) -> AppSettings:
        if self._qsettings.contains(f"{TIMERS_ARRAY}/size"):
            timers = self._load_timers()  # may be empty: the user deleted every timer
        else:
            timers = [self._read_timer(fallback_id=None)]  # first launch or legacy file

        selected: str | None = str(self._qsettings.value(SELECTED_KEY, ""))
        if selected not in {t.id for t in timers}:
            selected = timers[0].id if timers else None
        return AppSettings(
            timers=tuple(timers),
            selected_id=selected,
            show_done=bool(_coerce(self._qsettings.value(SHOW_DONE_KEY, False), False)),
            sound=self._load_sound(),
            google=self._load_google(),
            window_geometry=str(self._qsettings.value(GEOMETRY_KEY, "")),
        )

    def save(self, settings: AppSettings) -> None:
        for key in LEGACY_TIMER_KEYS:
            self._qsettings.remove(key)
        self._qsettings.remove(TIMERS_ARRAY)
        self._qsettings.beginWriteArray(TIMERS_ARRAY, len(settings.timers))
        for index, timer in enumerate(settings.timers):
            self._qsettings.setArrayIndex(index)
            for f in fields(TimerSettings):
                value = getattr(timer, f.name)
                self._qsettings.setValue(f.name, "" if value is None else value)
        self._qsettings.endArray()
        self._qsettings.setValue(f"{TIMERS_ARRAY}/size", len(settings.timers))
        self._qsettings.setValue(SELECTED_KEY, settings.selected_id or "")
        self._qsettings.setValue(SHOW_DONE_KEY, settings.show_done)
        self._qsettings.setValue(GEOMETRY_KEY, settings.window_geometry)
        for attr, key in SOUND_KEYS.items():
            self._qsettings.setValue(key, getattr(settings.sound, attr))
        for attr, key in GOOGLE_KEYS.items():
            self._qsettings.setValue(key, getattr(settings.google, attr))
        self._qsettings.sync()

    def _load_timers(self) -> list[TimerSettings]:
        timers: list[TimerSettings] = []
        seen: set[str] = set()
        size = self._qsettings.beginReadArray(TIMERS_ARRAY)
        for index in range(size):
            self._qsettings.setArrayIndex(index)
            timer_id = str(self._qsettings.value("id", "")).strip()
            if not timer_id or timer_id in seen:
                continue
            seen.add(timer_id)
            timers.append(self._read_timer(fallback_id=timer_id))
        self._qsettings.endArray()
        return timers

    def _read_timer(self, fallback_id: str | None) -> TimerSettings:
        """Read TimerSettings fields from the current QSettings group or array entry."""
        defaults = TimerSettings() if fallback_id is None else TimerSettings(id=fallback_id)
        values = {}
        for f in fields(TimerSettings):
            if f.name == "id":
                continue
            default = getattr(defaults, f.name)
            raw = self._qsettings.value(f.name, "" if default is None else default)
            values[f.name] = _coerce(raw, "" if default is None else default)
        return TimerSettings(id=defaults.id, **values).clamped()

    def _load_sound(self) -> SoundSettings:
        defaults = SoundSettings()
        values = {
            attr: _coerce(
                self._qsettings.value(key, getattr(defaults, attr)), getattr(defaults, attr)
            )
            for attr, key in SOUND_KEYS.items()
        }
        return SoundSettings(**values).clamped()

    def _load_google(self) -> GoogleSettings:
        defaults = GoogleSettings()
        values = {
            attr: _coerce(
                self._qsettings.value(key, getattr(defaults, attr)), getattr(defaults, attr)
            )
            for attr, key in GOOGLE_KEYS.items()
        }
        return GoogleSettings(**values).clamped()


def _coerce(raw: object, default: int | bool | str) -> int | bool | str:
    """Convert an INI string back to the default's type, falling back to the default."""
    if isinstance(default, str):
        return str(raw)
    if isinstance(default, bool):
        if isinstance(raw, bool):
            return raw
        text = str(raw).strip().lower()
        if text in ("true", "1"):
            return True
        if text in ("false", "0"):
            return False
        return default
    try:
        return int(raw)  # type: ignore[call-overload]
    except (TypeError, ValueError):
        return default
