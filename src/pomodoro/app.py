import re
import sys
from dataclasses import replace

from PySide6.QtWidgets import QApplication, QDialog

from pomodoro.core.phases import Phase
from pomodoro.core.settings import ALARM_SOUNDS, AppSettings, TimerSettings, new_timer_id
from pomodoro.services.settings_service import SettingsService
from pomodoro.services.sound_service import SoundService
from pomodoro.services.timer_manager import TimerManager
from pomodoro.ui import theme
from pomodoro.ui.main_window import MainWindow
from pomodoro.ui.settings_dialog import SettingsDialog
from pomodoro.ui.timer_settings_dialog import TimerSettingsDialog


def _unique_name(name: str, taken: set[str]) -> str:
    """'Work' -> 'Work 2'; duplicating 'Work 2' gives 'Work 3', not 'Work 2 2'."""
    if name not in taken:
        return name
    base = re.sub(r" \d+$", "", name)
    number = 2
    while f"{base} {number}" in taken:
        number += 1
    return f"{base} {number}"


def run() -> int:
    app = QApplication(sys.argv)
    app.setApplicationName("Pomodoro")
    app.setStyleSheet(theme.STYLESHEET)

    settings_service = SettingsService()
    loaded = settings_service.load()
    sound_settings = loaded.sound

    manager = TimerManager(loaded.timers)
    sound = SoundService()
    sound.configure(enabled=sound_settings.enabled, volume=sound_settings.volume)

    def on_phase_finished(timer_id: str, _phase: Phase) -> None:
        sound.play_alarm(manager.settings(timer_id).alarm_sound)

    manager.phase_finished.connect(on_phase_finished)

    window = MainWindow(manager, loaded.selected_id)

    def save() -> None:
        settings_service.save(
            AppSettings(
                timers=manager.all_settings(),
                selected_id=window.selected_id(),
                sound=sound_settings,
            )
        )

    def selected_alarm() -> str:
        timer_id = window.selected_id()
        return manager.settings(timer_id).alarm_sound if timer_id else ALARM_SOUNDS[0]

    def taken_names() -> set[str]:
        return {s.name for s in manager.all_settings()}

    def add_timer(template: TimerSettings) -> None:
        new = replace(template, id=new_timer_id(), name=_unique_name(template.name, taken_names()))
        manager.add(new)
        window.select(new.id)
        save()

    def edit_timer(timer_id: str) -> None:
        dialog = TimerSettingsDialog(manager.settings(timer_id), manager.groups(), window)
        dialog.preview_requested.connect(lambda alarm: sound.preview(alarm, sound_settings.volume))
        if dialog.exec() == QDialog.DialogCode.Accepted:
            manager.update(dialog.settings())
            save()

    def edit_settings() -> None:
        nonlocal sound_settings
        dialog = SettingsDialog(sound_settings, window)
        dialog.preview_requested.connect(lambda volume: sound.preview(selected_alarm(), volume))
        if dialog.exec() == QDialog.DialogCode.Accepted:
            sound_settings = dialog.settings()
            sound.configure(enabled=sound_settings.enabled, volume=sound_settings.volume)
            save()

    def delete_timer(timer_id: str) -> None:
        if manager.remove(timer_id):
            save()

    def move_to_group(timer_id: str, group: str) -> None:
        manager.set_group(timer_id, group or None)
        save()

    def rename_group(old: str, new: str | None) -> None:
        manager.rename_group(old, new)
        save()

    window.add_requested.connect(lambda: add_timer(TimerSettings()))
    window.add_to_group_requested.connect(lambda group: add_timer(TimerSettings(group=group)))
    window.move_to_group_requested.connect(move_to_group)
    window.rename_group_requested.connect(rename_group)
    window.ungroup_requested.connect(lambda group: rename_group(group, None))
    window.duplicate_requested.connect(lambda timer_id: add_timer(manager.settings(timer_id)))
    window.delete_requested.connect(delete_timer)
    window.edit_requested.connect(edit_timer)
    window.settings_requested.connect(edit_settings)
    window.selection_changed.connect(lambda _timer_id: save())
    window.resize(620, 460)
    window.show()
    return app.exec()
