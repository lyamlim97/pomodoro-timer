import os
import sys

from PySide6.QtWidgets import QApplication, QDialog

from pomodoro.core.phases import Durations
from pomodoro.core.settings import Settings
from pomodoro.services.settings_service import SettingsService
from pomodoro.services.sound_service import SoundService
from pomodoro.services.timer_service import TimerService
from pomodoro.ui import theme
from pomodoro.ui.main_window import MainWindow
from pomodoro.ui.settings_dialog import SettingsDialog


def _durations_for(settings: Settings) -> Durations:
    """POMODORO_DEBUG_SECONDS=N shortens every phase to N seconds, for manual testing."""
    durations = settings.to_durations()
    debug = os.environ.get("POMODORO_DEBUG_SECONDS")
    if debug:
        seconds = int(debug)
        return Durations(
            work_s=seconds,
            short_break_s=seconds,
            long_break_s=seconds,
            sessions_before_long_break=durations.sessions_before_long_break,
        )
    return durations


def _apply(timer: TimerService, sound: SoundService, settings: Settings) -> None:
    timer.configure(
        _durations_for(settings),
        auto_start_breaks=settings.auto_start_breaks,
        auto_start_work=settings.auto_start_work,
    )
    sound.configure(
        enabled=settings.sound_enabled, volume=settings.volume, alarm=settings.alarm_sound
    )


def run() -> int:
    app = QApplication(sys.argv)
    app.setApplicationName("Pomodoro")
    app.setStyleSheet(theme.STYLESHEET)

    settings_service = SettingsService()
    timer = TimerService()
    sound = SoundService()
    _apply(timer, sound, settings_service.load())
    timer.phase_finished.connect(lambda _phase: sound.play_alarm())

    window = MainWindow(timer)

    def edit_settings() -> None:
        dialog = SettingsDialog(settings_service.load(), window)
        dialog.preview_requested.connect(sound.preview)
        if dialog.exec() == QDialog.DialogCode.Accepted:
            new_settings = dialog.settings()
            settings_service.save(new_settings)
            _apply(timer, sound, new_settings)

    window.settings_requested.connect(edit_settings)
    window.resize(360, 460)
    window.show()
    return app.exec()
