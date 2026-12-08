from collections.abc import Callable, Mapping, Sequence
from dataclasses import asdict, fields, replace
from pathlib import Path

from PySide6.QtCore import QSettings

from pomodoro.core.settings import (
    OWN_FIELDS,
    AppSettings,
    GoogleSettings,
    SoundSettings,
    TimerSettings,
)

ORGANIZATION = "PomodoroTimer"
APPLICATION = "settings"
TIMERS_ARRAY = "timers"
TASK_SETTINGS_ARRAY = "google_task_settings"
TASK_ID_KEY = "google_task_id"
SELECTED_KEY = "selected_timer"
SHOW_DONE_KEY = "show_done_timers"
GEOMETRY_KEY = "window_geometry"
# Dataclass attribute -> INI key.
TIMER_KEYS = {f.name: f.name for f in fields(TimerSettings) if f.name != "id"}
OWN_KEYS = {name: name for name in OWN_FIELDS}
SOUND_KEYS = {"enabled": "sound_enabled", "volume": "volume"}
GOOGLE_KEYS = {
    "sync_interval_min": "google_sync_interval_min",
    "show_completed": "google_show_completed",
}
# Single-timer files written before multiple timers existed keep these at the top level.
LEGACY_TIMER_KEYS = OWN_FIELDS

type Scalar = int | bool | str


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
            # May be empty: the user deleted every timer.
            timers = list(self._read_array(TIMERS_ARRAY, "id", self._read_timer).values())
        else:
            timers = [self._read_timer(None)]  # first launch or legacy file

        selected: str | None = str(self._qsettings.value(SELECTED_KEY, ""))
        if selected not in {t.id for t in timers}:
            selected = timers[0].id if timers else None
        return AppSettings(
            timers=tuple(timers),
            selected_id=selected,
            show_done=bool(_coerce(self._qsettings.value(SHOW_DONE_KEY, False), False)),
            sound=SoundSettings(**self._read_values(SoundSettings(), SOUND_KEYS)).clamped(),
            google=GoogleSettings(**self._read_values(GoogleSettings(), GOOGLE_KEYS)).clamped(),
            window_geometry=str(self._qsettings.value(GEOMETRY_KEY, "")),
            # Empty in files written before they were kept.
            task_settings=self._read_array(TASK_SETTINGS_ARRAY, TASK_ID_KEY, self._read_task),
        )

    def save(self, settings: AppSettings) -> None:
        for key in LEGACY_TIMER_KEYS:
            self._qsettings.remove(key)
        self._write_array(TIMERS_ARRAY, [asdict(timer) for timer in settings.timers])
        self._write_array(
            TASK_SETTINGS_ARRAY,
            [
                {TASK_ID_KEY: task_id} | {name: getattr(own, name) for name in OWN_FIELDS}
                for task_id, own in settings.task_settings.items()
            ],
        )
        self._qsettings.setValue(SELECTED_KEY, settings.selected_id or "")
        self._qsettings.setValue(SHOW_DONE_KEY, settings.show_done)
        self._qsettings.setValue(GEOMETRY_KEY, settings.window_geometry)
        for values, keys in ((settings.sound, SOUND_KEYS), (settings.google, GOOGLE_KEYS)):
            for attr, key in keys.items():
                self._qsettings.setValue(key, getattr(values, attr))
        self._qsettings.sync()

    def _read_timer(self, timer_id: str | None) -> TimerSettings:
        """Read TimerSettings from the current QSettings group or array entry."""
        defaults = TimerSettings() if timer_id is None else TimerSettings(id=timer_id)
        return replace(defaults, **self._read_values(defaults, TIMER_KEYS)).clamped()

    def _read_task(self, task_id: str) -> TimerSettings:
        """Read a Google task's own timer settings from the current array entry."""
        return TimerSettings(id=task_id, **self._read_values(TimerSettings(), OWN_KEYS)).clamped()

    def _read_values(self, defaults: object, keys: Mapping[str, str]) -> dict[str, Scalar]:
        """Each attribute in `keys`, read from its INI key and typed like its default.

        None defaults are stored as "" (clamped() turns "" back into None).
        """
        values: dict[str, Scalar] = {}
        for attr, key in keys.items():
            default = getattr(defaults, attr)
            default = "" if default is None else default
            values[attr] = _coerce(self._qsettings.value(key, default), default)
        return values

    def _read_array[T](self, name: str, id_key: str, read: Callable[[str], T]) -> dict[str, T]:
        """Entries of array `name` by id, in order; blank and repeated ids are skipped."""
        result: dict[str, T] = {}
        size = self._qsettings.beginReadArray(name)
        for index in range(size):
            self._qsettings.setArrayIndex(index)
            entry_id = str(self._qsettings.value(id_key, "")).strip()
            if entry_id and entry_id not in result:
                result[entry_id] = read(entry_id)
        self._qsettings.endArray()
        return result

    def _write_array(self, name: str, rows: Sequence[Mapping[str, object]]) -> None:
        self._qsettings.remove(name)
        self._qsettings.beginWriteArray(name, len(rows))
        for index, row in enumerate(rows):
            self._qsettings.setArrayIndex(index)
            for key, value in row.items():
                self._qsettings.setValue(key, "" if value is None else value)
        self._qsettings.endArray()
        self._qsettings.setValue(f"{name}/size", len(rows))


def _coerce(raw: object, default: Scalar) -> Scalar:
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
