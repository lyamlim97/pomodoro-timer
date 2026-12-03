from dataclasses import fields
from pathlib import Path

from PySide6.QtCore import QSettings

from pomodoro.core.settings import Settings

ORGANIZATION = "PomodoroTimer"
APPLICATION = "settings"


class SettingsService:
    """Loads and saves Settings as INI (default: %APPDATA%/PomodoroTimer/settings.ini)."""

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

    def load(self) -> Settings:
        defaults = Settings()
        values = {}
        for field in fields(Settings):
            default = getattr(defaults, field.name)
            raw = self._qsettings.value(field.name, default)
            values[field.name] = _coerce(raw, default)
        return Settings(**values).clamped()

    def save(self, settings: Settings) -> None:
        for field in fields(Settings):
            self._qsettings.setValue(field.name, getattr(settings, field.name))
        self._qsettings.sync()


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
