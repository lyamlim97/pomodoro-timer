import re
import sys
from dataclasses import replace
from pathlib import Path

from PySide6.QtWidgets import QApplication, QDialog, QMessageBox

from pomodoro.core.google_merge import (
    RemoteList,
    RemoteTask,
    SyncResult,
    forget,
    merge,
    remember,
    restore_base,
    timer_from_task,
)
from pomodoro.core.phases import Phase
from pomodoro.core.settings import ALARM_SOUNDS, AppSettings, TimerSettings, new_timer_id
from pomodoro.services.google_sync import GoogleSync
from pomodoro.services.google_tasks_client import TOKEN_FILE, GoogleTasksClient
from pomodoro.services.settings_service import SettingsService
from pomodoro.services.sound_service import SoundService
from pomodoro.services.timer_manager import TimerManager
from pomodoro.ui import theme, title_bar
from pomodoro.ui.main_window import MainWindow
from pomodoro.ui.new_task_dialog import NewTaskDialog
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
    if sys.platform == "win32":
        # Its own taskbar entry and icon, instead of being grouped under python.exe.
        import ctypes

        ctypes.windll.shell32.SetCurrentProcessExplicitAppUserModelID("pomodoro.timer")
    app = QApplication(sys.argv)
    app.setApplicationName("Pomodoro")
    app.setWindowIcon(theme.app_icon())
    title_bar.install(app)
    app.setStyleSheet(theme.STYLESHEET)

    settings_service = SettingsService()
    loaded = settings_service.load()
    sound_settings = loaded.sound
    google_settings = loaded.google
    # Seeded from the loaded timers too, so settings saved before this store existed are kept.
    task_memory = remember(loaded.task_settings, loaded.timers)

    manager = TimerManager(loaded.timers)
    google = GoogleSync(
        GoogleTasksClient(Path(settings_service.file_path).parent / TOKEN_FILE),
        google_settings.sync_interval_min,
        google_settings.show_completed,
    )
    sound = SoundService()
    sound.configure(enabled=sound_settings.enabled, volume=sound_settings.volume)

    def on_phase_finished(timer_id: str, _phase: Phase) -> None:
        sound.play_alarm(manager.settings(timer_id).alarm_sound)

    manager.phase_finished.connect(on_phase_finished)

    window = MainWindow(manager, loaded.selected_id, loaded.show_done)

    def save() -> None:
        nonlocal task_memory
        task_memory = remember(task_memory, manager.all_settings())
        settings_service.save(
            AppSettings(
                timers=manager.all_settings(),
                selected_id=window.selected_id(),
                show_done=window.shows_done(),
                sound=sound_settings,
                google=google_settings,
                window_geometry=window.saved_geometry(),
                task_settings=task_memory,
            )
        )

    def selected_alarm() -> str:
        timer_id = window.selected_id()
        return manager.settings(timer_id).alarm_sound if timer_id else ALARM_SOUNDS[0]

    def taken_names() -> set[str]:
        return {s.name for s in manager.all_settings()}

    def add_timer(template: TimerSettings) -> None:
        new = replace(
            template,
            id=new_timer_id(),
            name=_unique_name(template.name, taken_names()),
            done=False,
        )
        manager.add(new)
        window.open_timer(new.id)
        save()

    def edit_timer(timer_id: str) -> None:
        original = manager.settings(timer_id)
        dialog = TimerSettingsDialog(original, manager.groups(), window, google_lists=google.lists)
        dialog.preview_requested.connect(lambda alarm: sound.preview(alarm, sound_settings.volume))
        if dialog.exec() != QDialog.DialogCode.Accepted:
            return
        wanted = dialog.settings()
        if not original.is_google:
            manager.update(wanted)
            save()
            return
        # Durations and alarm apply now; the task's title, list and due date once Google agrees.
        manager.update(
            replace(
                wanted,
                name=original.name,
                google_list_id=original.google_list_id,
                google_list_title=original.google_list_title,
                due=original.due,
            )
        )
        save()
        if (wanted.name, wanted.google_list_id, wanted.due) != (
            original.name,
            original.google_list_id,
            original.due,
        ):
            google.update_task(
                timer_id,
                original.google_list_id or "",
                original.google_task_id or "",
                wanted.name,
                wanted.due,
                RemoteList(wanted.google_list_id or "", wanted.google_list_title or ""),
            )

    def edit_settings() -> None:
        nonlocal sound_settings, google_settings
        dialog = SettingsDialog(sound_settings, google_settings, window)
        dialog.preview_requested.connect(lambda volume: sound.preview(selected_alarm(), volume))
        dialog.sign_in_requested.connect(google.sign_in)
        dialog.sign_out_requested.connect(google.sign_out)

        def show_google_state(*_args) -> None:
            dialog.set_google_state(
                available=google.is_available(), signed_in=google.is_signed_in()
            )

        show_google_state()
        google.signed_in_changed.connect(show_google_state)
        google.failed.connect(show_google_state)
        try:
            accepted = dialog.exec() == QDialog.DialogCode.Accepted
        finally:
            google.signed_in_changed.disconnect(show_google_state)
            google.failed.disconnect(show_google_state)
        if accepted:
            sound_settings = dialog.settings()
            sound.configure(enabled=sound_settings.enabled, volume=sound_settings.volume)
            google_settings = dialog.google_settings()
            google.set_interval(google_settings.sync_interval_min)
            save()

    def apply_google_tasks(synced: SyncResult) -> None:
        window.set_google_lists(synced.lists)
        window.set_completed_tasks(synced.completed)
        result = merge(manager.all_settings(), synced.tasks, task_memory)
        for timer_id in result.removed_ids:
            manager.remove(timer_id)
        for settings in result.updated:
            manager.update(settings)
        for settings in result.added:
            manager.add(settings)
        if result.added or result.updated or result.removed_ids:
            save()

    def complete_task(timer_id: str) -> None:
        settings = manager.settings(timer_id)
        if settings.is_google:
            google.complete(timer_id, settings.google_list_id or "", settings.google_task_id)

    def on_task_completed(timer_id: str) -> None:
        if timer_id not in manager.ids():
            return
        name = manager.settings(timer_id).name
        manager.remove(timer_id)
        save()
        undo = "Untick it below to undo." if google.show_completed else "Turn on ✓ to undo."
        window.show_status(f"Completed “{name}”. {undo}")
        if google.show_completed:
            google.refresh()  # list it under "completed"

    def set_show_completed(show: bool) -> None:
        nonlocal google_settings
        google_settings = replace(google_settings, show_completed=show)
        save()
        if not show:
            window.set_completed_tasks(())
        google.set_show_completed(show)

    def on_task_reopened(task: RemoteTask) -> None:
        window.set_completed_tasks(t for t in window.completed_tasks() if t.task_id != task.task_id)
        if all(s.google_task_id != task.task_id for s in manager.all_settings()):
            on_task_created(task, restore_base(task_memory, task.task_id))

    def new_task(list_id: str) -> None:
        if not google.lists:
            window.show_status("Sync with Google Tasks first, then add the task.")
            return
        dialog = NewTaskDialog(google.lists, list_id, window)
        if dialog.exec() == QDialog.DialogCode.Accepted:
            google.create_task(dialog.task_list(), dialog.title(), dialog.due())

    def on_task_created(task: RemoteTask, base: TimerSettings | None = None) -> None:
        timer = timer_from_task(task, base)
        manager.add(timer)
        window.select(timer.id)
        save()

    def on_task_updated(timer_id: str, task: RemoteTask) -> None:
        if timer_id in manager.ids():
            manager.update(timer_from_task(task, manager.settings(timer_id)))
            save()

    def on_signed_in_changed(signed_in: bool) -> None:
        window.set_google_enabled(signed_in)
        if not signed_in:
            apply_google_tasks(SyncResult())  # signing out removes every Google timer

    def on_google_failed(message: str) -> None:
        window.reset_task_ticks()
        QMessageBox.warning(window, "Google Tasks", message)

    google.synced.connect(apply_google_tasks)
    google.completed.connect(on_task_completed)
    google.task_created.connect(on_task_created)
    google.task_updated.connect(on_task_updated)
    google.task_reopened.connect(on_task_reopened)
    window.reopen_requested.connect(google.reopen_task)
    window.show_completed_changed.connect(set_show_completed)
    window.set_show_completed(google_settings.show_completed)
    window.new_task_requested.connect(new_task)
    google.signed_in_changed.connect(on_signed_in_changed)
    google.failed.connect(on_google_failed)
    google.sync_failed.connect(lambda message: window.show_status(f"Google Tasks: {message}"))
    window.complete_requested.connect(complete_task)
    window.refresh_requested.connect(google.refresh)
    google.syncing_changed.connect(window.set_syncing)
    window.set_google_enabled(google.is_signed_in())

    def set_done(timer_id: str, done: bool) -> None:
        if done and manager.timer(timer_id).is_running:
            manager.timer(timer_id).pause()
        manager.update(replace(manager.settings(timer_id), done=done))
        save()
        if done and not window.shows_done():
            name = manager.settings(timer_id).name
            window.show_status(f"Marked “{name}” done. Turn on ✓ under My timers to undo.")

    def delete_timer(timer_id: str) -> None:
        settings = manager.settings(timer_id)
        if settings.is_google:  # the timer goes once Google has deleted the task
            google.delete_task(timer_id, settings.google_list_id or "", settings.google_task_id)
        elif manager.remove(timer_id):
            save()

    def on_task_deleted(timer_id: str) -> None:
        nonlocal task_memory
        if timer_id not in manager.ids():
            return
        settings = manager.settings(timer_id)
        name = settings.name
        manager.remove(timer_id)
        task_memory = forget(task_memory, settings.google_task_id or "")  # can't come back
        save()
        window.show_status(f"Deleted “{name}” from Google Tasks.")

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
    google.deleted.connect(on_task_deleted)
    window.done_changed.connect(set_done)
    window.show_done_changed.connect(lambda _show: save())
    window.edit_requested.connect(edit_timer)
    window.settings_requested.connect(edit_settings)
    window.selection_changed.connect(lambda _timer_id: save())
    if not window.restore_saved_geometry(loaded.window_geometry):
        window.resize(400, 560)  # first launch
    app.aboutToQuit.connect(save)  # keep where the window was moved or resized to
    window.show()
    google.refresh()
    return app.exec()
