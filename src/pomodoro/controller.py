import re
from dataclasses import replace

from PySide6.QtCore import QObject
from PySide6.QtWidgets import QDialog, QMessageBox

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
from pomodoro.services.settings_service import SettingsService
from pomodoro.services.sound_service import SoundService
from pomodoro.services.timer_manager import TimerManager
from pomodoro.ui.main_window import MainWindow
from pomodoro.ui.new_task_dialog import NewTaskDialog
from pomodoro.ui.settings_dialog import SettingsDialog
from pomodoro.ui.timer_settings_dialog import TimerSettingsDialog


def unique_name(name: str, taken: set[str]) -> str:
    """'Work' -> 'Work 2'; duplicating 'Work 2' gives 'Work 3', not 'Work 2 2'."""
    if name not in taken:
        return name
    base = re.sub(r" \d+$", "", name)
    number = 2
    while f"{base} {number}" in taken:
        number += 1
    return f"{base} {number}"


class AppController(QObject):
    """Connects the window, the timers, Google Tasks and sound, and saves after each change."""

    def __init__(
        self,
        loaded: AppSettings,
        settings_service: SettingsService,
        manager: TimerManager,
        google: GoogleSync,
        sound: SoundService,
        window: MainWindow,
        parent: QObject | None = None,
    ) -> None:
        super().__init__(parent)
        self._settings_service = settings_service
        self._manager = manager
        self._google = google
        self._sound = sound
        self._window = window
        self._sound_settings = loaded.sound
        self._google_settings = loaded.google
        # Seeded from the loaded timers too, so settings saved before this store existed are kept.
        self._task_memory = remember(loaded.task_settings, loaded.timers)

        sound.configure(self._sound_settings)
        self._connect_signals()
        window.set_show_completed(self._google_settings.show_completed)
        window.set_google_enabled(google.is_signed_in())

    def _connect_signals(self) -> None:
        manager, google, window = self._manager, self._google, self._window
        manager.phase_finished.connect(self._on_phase_finished)

        google.synced.connect(self.apply_google_tasks)
        google.completed.connect(self._on_task_completed)
        google.task_created.connect(self._on_task_created)
        google.task_updated.connect(self._on_task_updated)
        google.task_reopened.connect(self._on_task_reopened)
        google.deleted.connect(self._on_task_deleted)
        google.signed_in_changed.connect(self._on_signed_in_changed)
        google.failed.connect(self._on_google_failed)
        google.sync_failed.connect(lambda message: window.show_status(f"Google Tasks: {message}"))
        google.syncing_changed.connect(window.set_syncing)

        window.reopen_requested.connect(google.reopen_task)
        window.show_completed_changed.connect(self.set_show_completed)
        window.new_task_requested.connect(self.new_task)
        window.complete_requested.connect(self.complete_task)
        window.refresh_requested.connect(google.refresh)
        window.add_requested.connect(lambda: self.add_timer(TimerSettings()))
        window.add_to_group_requested.connect(
            lambda group: self.add_timer(TimerSettings(group=group))
        )
        window.move_to_group_requested.connect(self.move_to_group)
        window.rename_group_requested.connect(self.rename_group)
        window.ungroup_requested.connect(lambda group: self.rename_group(group, None))
        window.duplicate_requested.connect(
            lambda timer_id: self.add_timer(manager.settings(timer_id))
        )
        window.delete_requested.connect(self.delete_timer)
        window.done_changed.connect(self.set_done)
        window.show_done_changed.connect(lambda _show: self.save())
        window.edit_requested.connect(self.edit_timer)
        window.settings_requested.connect(self.edit_settings)
        window.selection_changed.connect(lambda _timer_id: self.save())

    def save(self) -> None:
        manager, window = self._manager, self._window
        self._task_memory = remember(self._task_memory, manager.all_settings())
        self._settings_service.save(
            AppSettings(
                timers=manager.all_settings(),
                selected_id=window.selected_id(),
                show_done=window.shows_done(),
                sound=self._sound_settings,
                google=self._google_settings,
                window_geometry=window.saved_geometry(),
                task_settings=self._task_memory,
            )
        )

    # Local timers

    def add_timer(self, template: TimerSettings) -> None:
        taken = {s.name for s in self._manager.all_settings()}
        new = replace(
            template, id=new_timer_id(), name=unique_name(template.name, taken), done=False
        )
        self._manager.add(new)
        self._window.open_timer(new.id)
        self.save()

    def set_done(self, timer_id: str, done: bool) -> None:
        manager = self._manager
        if done and manager.timer(timer_id).is_running:
            manager.timer(timer_id).pause()
        manager.update(replace(manager.settings(timer_id), done=done))
        self.save()
        if done and not self._window.shows_done():
            name = manager.settings(timer_id).name
            self._window.show_status(f"Marked “{name}” done. Turn on ✓ under My timers to undo.")

    def delete_timer(self, timer_id: str) -> None:
        settings = self._manager.settings(timer_id)
        if settings.is_google:  # the timer goes once Google has deleted the task
            self._google.delete_task(
                timer_id, settings.google_list_id or "", settings.google_task_id
            )
        elif self._manager.remove(timer_id):
            self.save()

    def move_to_group(self, timer_id: str, group: str) -> None:
        self._manager.set_group(timer_id, group or None)
        self.save()

    def rename_group(self, old: str, new: str | None) -> None:
        self._manager.rename_group(old, new)
        self.save()

    # Dialogs

    def edit_timer(self, timer_id: str) -> None:
        original = self._manager.settings(timer_id)
        dialog = TimerSettingsDialog(
            original, self._manager.groups(), self._window, google_lists=self._google.lists
        )
        dialog.preview_requested.connect(
            lambda alarm: self._sound.preview(alarm, self._sound_settings.volume)
        )
        if dialog.exec() != QDialog.DialogCode.Accepted:
            return
        wanted = dialog.settings()
        if not original.is_google:
            self._manager.update(wanted)
            self.save()
            return
        # Durations and alarm apply now; the task's title, list and due date once Google agrees.
        self._manager.update(
            replace(
                wanted,
                name=original.name,
                google_list_id=original.google_list_id,
                google_list_title=original.google_list_title,
                due=original.due,
            )
        )
        self.save()
        if (wanted.name, wanted.google_list_id, wanted.due) != (
            original.name,
            original.google_list_id,
            original.due,
        ):
            self._google.update_task(
                timer_id,
                original.google_list_id or "",
                original.google_task_id or "",
                wanted.name,
                wanted.due,
                RemoteList(wanted.google_list_id or "", wanted.google_list_title or ""),
            )

    def edit_settings(self) -> None:
        google = self._google
        dialog = SettingsDialog(self._sound_settings, self._google_settings, self._window)
        dialog.preview_requested.connect(
            lambda volume: self._sound.preview(self._selected_alarm(), volume)
        )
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
            self._sound_settings = dialog.settings()
            self._sound.configure(self._sound_settings)
            self._google_settings = dialog.google_settings()
            google.set_interval(self._google_settings.sync_interval_min)
            self.save()

    def new_task(self, list_id: str) -> None:
        if not self._google.lists:
            self._window.show_status("Sync with Google Tasks first, then add the task.")
            return
        dialog = NewTaskDialog(self._google.lists, list_id, self._window)
        if dialog.exec() == QDialog.DialogCode.Accepted:
            self._google.create_task(dialog.task_list(), dialog.title(), dialog.due())

    def _selected_alarm(self) -> str:
        timer_id = self._window.selected_id()
        return self._manager.settings(timer_id).alarm_sound if timer_id else ALARM_SOUNDS[0]

    def _on_phase_finished(self, timer_id: str, _phase: Phase) -> None:
        self._sound.play_alarm(self._manager.settings(timer_id).alarm_sound)

    # Google Tasks

    def apply_google_tasks(self, synced: SyncResult) -> None:
        manager = self._manager
        self._window.set_google_lists(synced.lists)
        self._window.set_completed_tasks(synced.completed)
        result = merge(manager.all_settings(), synced.tasks, self._task_memory)
        for timer_id in result.removed_ids:
            manager.remove(timer_id)
        for settings in result.updated:
            manager.update(settings)
        for settings in result.added:
            manager.add(settings)
        if result.added or result.updated or result.removed_ids:
            self.save()

    def complete_task(self, timer_id: str) -> None:
        settings = self._manager.settings(timer_id)
        if settings.is_google:
            self._google.complete(timer_id, settings.google_list_id or "", settings.google_task_id)

    def set_show_completed(self, show: bool) -> None:
        self._google_settings = replace(self._google_settings, show_completed=show)
        self.save()
        if not show:
            self._window.set_completed_tasks(())
        self._google.set_show_completed(show)

    def _on_task_completed(self, timer_id: str) -> None:
        if timer_id not in self._manager.ids():
            return
        name = self._manager.settings(timer_id).name
        self._manager.remove(timer_id)
        self.save()
        show_completed = self._google.show_completed
        undo = "Untick it below to undo." if show_completed else "Turn on ✓ to undo."
        self._window.show_status(f"Completed “{name}”. {undo}")
        if show_completed:
            self._google.refresh()  # list it under "completed"

    def _on_task_reopened(self, task: RemoteTask) -> None:
        window = self._window
        window.set_completed_tasks(t for t in window.completed_tasks() if t.task_id != task.task_id)
        if all(s.google_task_id != task.task_id for s in self._manager.all_settings()):
            self._on_task_created(task, restore_base(self._task_memory, task.task_id))

    def _on_task_created(self, task: RemoteTask, base: TimerSettings | None = None) -> None:
        timer = timer_from_task(task, base)
        self._manager.add(timer)
        self._window.select(timer.id)
        self.save()

    def _on_task_updated(self, timer_id: str, task: RemoteTask) -> None:
        if timer_id in self._manager.ids():
            self._manager.update(timer_from_task(task, self._manager.settings(timer_id)))
            self.save()

    def _on_task_deleted(self, timer_id: str) -> None:
        if timer_id not in self._manager.ids():
            return
        settings = self._manager.settings(timer_id)
        self._manager.remove(timer_id)
        # It can't come back.
        self._task_memory = forget(self._task_memory, settings.google_task_id or "")
        self.save()
        self._window.show_status(f"Deleted “{settings.name}” from Google Tasks.")

    def _on_signed_in_changed(self, signed_in: bool) -> None:
        self._window.set_google_enabled(signed_in)
        if not signed_in:
            self.apply_google_tasks(SyncResult())  # signing out removes every Google timer

    def _on_google_failed(self, message: str) -> None:
        self._window.reset_task_ticks()
        QMessageBox.warning(self._window, "Google Tasks", message)
