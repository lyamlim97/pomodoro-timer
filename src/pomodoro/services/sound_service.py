from pathlib import Path

from PySide6.QtCore import QObject, QUrl
from PySide6.QtMultimedia import QSoundEffect

from pomodoro.core.settings import ALARM_SOUNDS, VOLUME_RANGE, SoundSettings
from pomodoro.paths import RESOURCES_DIR

SOUNDS_DIR = RESOURCES_DIR / "sounds"
MASTER_GAIN = 0.5  # the bundled WAVs are loud; 100% on the slider plays at this level


def alarm_path(name: str) -> Path:
    return SOUNDS_DIR / f"{name}.wav"


def _load(effect: QSoundEffect, alarm: str, volume: int) -> None:
    source = QUrl.fromLocalFile(str(alarm_path(alarm)))
    if effect.source() != source:
        effect.setSource(source)
    effect.setVolume(MASTER_GAIN * volume / VOLUME_RANGE[1])


def _restart(effect: QSoundEffect) -> None:
    effect.stop()
    effect.play()


class SoundService(QObject):
    """Plays a timer's alarm when its phase finishes. On/off and volume apply to all timers."""

    def __init__(self, parent: QObject | None = None) -> None:
        super().__init__(parent)
        self._alarm = QSoundEffect(self)
        self._preview = QSoundEffect(self)
        self._settings = SoundSettings()
        _load(self._alarm, ALARM_SOUNDS[0], self._settings.volume)  # warm up: loading is async

    def configure(self, settings: SoundSettings) -> None:
        self._settings = settings

    def play_alarm(self, alarm: str) -> None:
        if self._settings.enabled:
            _load(self._alarm, alarm, self._settings.volume)
            _restart(self._alarm)

    def preview(self, alarm: str, volume: int) -> None:
        """Play a sound once, even when the alarm is off. Does not change the configuration."""
        _load(self._preview, alarm, volume)
        _restart(self._preview)
