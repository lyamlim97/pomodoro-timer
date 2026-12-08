from dataclasses import replace

import pytest
from fakes import INBOX, FakeClient

from pomodoro.controller import AppController, unique_name
from pomodoro.core.google_merge import RemoteTask, SyncResult
from pomodoro.core.settings import AppSettings, TimerSettings
from pomodoro.services.google_sync import GoogleSync
from pomodoro.services.settings_service import SettingsService
from pomodoro.services.sound_service import SoundService
from pomodoro.services.timer_manager import TimerManager
from pomodoro.ui.main_window import MainWindow

TASK = RemoteTask("t1", INBOX.list_id, INBOX.title, "Write report")


def test_unique_name_keeps_free_name():
    assert unique_name("Work", {"Study"}) == "Work"


def test_unique_name_numbers_duplicates():
    assert unique_name("Work", {"Work", "Work 2"}) == "Work 3"


def test_unique_name_does_not_stack_numbers():
    assert unique_name("Work 2", {"Work", "Work 2"}) == "Work 3"


@pytest.fixture
def app(qtbot, ini_path):
    """A controller over real services; Google is signed out unless a test signs in."""
    loaded = AppSettings(timers=(TimerSettings(id="a", name="Work"),), selected_id="a")
    manager = TimerManager(loaded.timers)
    google = GoogleSync(FakeClient(signed_in=False))
    window = MainWindow(manager, loaded.selected_id)
    qtbot.addWidget(window)
    controller = AppController(
        loaded, SettingsService(ini_path), manager, google, SoundService(), window
    )
    return controller, manager, window


def _saved(ini_path) -> AppSettings:
    return SettingsService(ini_path).load()


def test_add_timer_gets_a_unique_name_opens_and_saves(app, ini_path):
    controller, manager, window = app
    controller.add_timer(TimerSettings())
    controller.add_timer(manager.settings("a"))
    names = [s.name for s in manager.all_settings()]
    assert names == ["Work", "Pomodoro", "Work 2"]
    assert window.is_timer_open()
    assert window.selected_id() == manager.all_settings()[-1].id
    assert [t.name for t in _saved(ini_path).timers] == names


def test_duplicate_is_never_done(app):
    controller, manager, _window = app
    controller.set_done("a", True)
    controller.add_timer(manager.settings("a"))
    assert not manager.all_settings()[-1].done


def test_set_done_pauses_saves_and_explains_undo(app, ini_path):
    controller, manager, window = app
    manager.timer("a").start()
    controller.set_done("a", True)
    assert not manager.timer("a").is_running
    assert _saved(ini_path).timers[0].done
    assert "Marked “Work” done" in window.statusBar().currentMessage()


def test_group_changes_are_saved(app, ini_path):
    controller, _manager, _window = app
    controller.move_to_group("a", "Study")
    assert _saved(ini_path).timers[0].group == "Study"
    controller.rename_group("Study", None)
    assert _saved(ini_path).timers[0].group is None


def test_delete_local_timer(app, ini_path):
    controller, manager, _window = app
    controller.delete_timer("a")
    assert manager.ids() == []
    assert _saved(ini_path).timers == ()


def test_apply_google_tasks_adds_timers_and_lists(app, ini_path):
    controller, manager, window = app
    controller.apply_google_tasks(SyncResult(lists=(INBOX,), tasks=(TASK,)))
    google_timers = [s for s in manager.all_settings() if s.is_google]
    assert [(s.name, s.google_list_id) for s in google_timers] == [("Write report", "L1")]
    assert window._google_lists == {"L1": "Inbox"}
    assert len(_saved(ini_path).timers) == 2


def test_task_settings_survive_the_timer_going_away(app, ini_path):
    controller, manager, _window = app
    controller.apply_google_tasks(SyncResult(tasks=(TASK,)))
    timer = next(s for s in manager.all_settings() if s.is_google)
    manager.update(replace(timer, work_min=45))
    controller.save()  # as editing a timer does
    controller.apply_google_tasks(SyncResult())  # gone, e.g. completed elsewhere
    assert not any(s.is_google for s in manager.all_settings())
    controller.apply_google_tasks(SyncResult(tasks=(TASK,)))  # back again
    assert next(s for s in manager.all_settings() if s.is_google).work_min == 45
    assert _saved(ini_path).task_settings["t1"].work_min == 45


def test_deleted_task_forgets_its_settings(app, ini_path):
    controller, manager, window = app
    controller.apply_google_tasks(SyncResult(tasks=(TASK,)))
    timer = next(s for s in manager.all_settings() if s.is_google)
    manager.update(replace(timer, work_min=45))
    controller.save()  # as editing a timer does
    controller._google.deleted.emit(timer.id)
    assert timer.id not in manager.ids()
    assert "t1" not in _saved(ini_path).task_settings
    assert "Deleted “Write report”" in window.statusBar().currentMessage()


def test_show_completed_is_saved(app, ini_path):
    controller, _manager, _window = app
    controller.set_show_completed(True)
    assert _saved(ini_path).google.show_completed
    controller.set_show_completed(False)
    assert not _saved(ini_path).google.show_completed
