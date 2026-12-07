from PySide6.QtWidgets import QDialogButtonBox, QPushButton

from pomodoro.core.google_merge import RemoteList
from pomodoro.core.settings import TimerSettings
from pomodoro.ui.timer_settings_dialog import TimerSettingsDialog


def _dialog(qtbot, timer: TimerSettings) -> TimerSettingsDialog:
    dialog = TimerSettingsDialog(timer)
    qtbot.addWidget(dialog)
    return dialog


def test_dialog_round_trips_settings(qtbot):
    timer = TimerSettings(
        id="a",
        name="Study",
        group="School",
        work_min=40,
        sessions_before_long_break=2,
        auto_start_work=True,
        alarm_sound="chime",
    )
    assert _dialog(qtbot, timer).settings() == timer


def test_title_shows_timer_name(qtbot):
    assert _dialog(qtbot, TimerSettings(name="Gym")).windowTitle() == "Edit timer: Gym"


def test_has_no_global_sound_settings(qtbot):
    dialog = _dialog(qtbot, TimerSettings())
    assert not hasattr(dialog, "_volume")
    assert not hasattr(dialog, "_sound_enabled")


def test_blank_name_falls_back_to_default(qtbot):
    dialog = _dialog(qtbot, TimerSettings(name="Gym"))
    dialog._name.setText("   ")
    assert dialog.settings().name == "Pomodoro"


def test_restore_defaults_keeps_name_and_id(qtbot):
    dialog = _dialog(qtbot, TimerSettings(id="a", name="Gym", work_min=40, auto_start_breaks=True))
    button_box = dialog.findChild(QDialogButtonBox)
    button_box.button(QDialogButtonBox.StandardButton.RestoreDefaults).click()
    assert dialog.settings() == TimerSettings(id="a", name="Gym")


def test_preview_emits_selected_alarm(qtbot):
    dialog = _dialog(qtbot, TimerSettings(alarm_sound="digital"))
    preview = next(b for b in dialog.findChildren(QPushButton) if b.text() == "Preview")
    with qtbot.waitSignal(dialog.preview_requested) as blocker:
        preview.click()
    assert blocker.args == ["digital"]


def test_group_can_be_picked_or_typed(qtbot):
    dialog = TimerSettingsDialog(TimerSettings(group="Work"), groups=["Study", "Work"])
    qtbot.addWidget(dialog)
    assert dialog.settings().group == "Work"
    dialog._group.setCurrentIndex(dialog._group.findText("Study"))
    assert dialog.settings().group == "Study"
    dialog._group.setCurrentText("  Hobby ")
    assert dialog.settings().group == "Hobby"
    dialog._group.setCurrentText("")
    assert dialog.settings().group is None


def test_restore_defaults_keeps_group(qtbot):
    dialog = _dialog(qtbot, TimerSettings(id="a", name="Gym", group="Health", work_min=40))
    button_box = dialog.findChild(QDialogButtonBox)
    button_box.button(QDialogButtonBox.StandardButton.RestoreDefaults).click()
    assert dialog.settings() == TimerSettings(id="a", name="Gym", group="Health")


GOOGLE_TIMER = TimerSettings(
    id="g",
    name="Report",
    google_task_id="t",
    google_list_id="L1",
    google_list_title="Work",
    due="2026-12-05",
)
LISTS = (RemoteList("L1", "Work"), RemoteList("L2", "Errands"))


def _google_dialog(qtbot, timer=GOOGLE_TIMER):
    dialog = TimerSettingsDialog(timer, google_lists=LISTS)
    qtbot.addWidget(dialog)
    return dialog


def test_google_timer_shows_list_and_due_instead_of_group(qtbot):
    dialog = _google_dialog(qtbot)
    form = dialog.layout().itemAt(0).layout()
    assert not form.isRowVisible(dialog._group)
    assert form.isRowVisible(dialog._list)
    assert form.isRowVisible(dialog._due)
    assert dialog._list.currentText() == "Work"
    assert dialog._due.value() == "2026-12-05"
    assert not dialog._name.isReadOnly()


def test_local_timer_hides_list_and_due(qtbot):
    dialog = _dialog(qtbot, TimerSettings(group="Work"))
    form = dialog.layout().itemAt(0).layout()
    assert form.isRowVisible(dialog._group)
    assert not form.isRowVisible(dialog._list)
    assert not form.isRowVisible(dialog._due)


def test_google_timer_edits_name_list_and_due(qtbot):
    dialog = _google_dialog(qtbot)
    dialog._name.setText("Final report")
    dialog._list.setCurrentIndex(dialog._list.findData("L2"))
    dialog._due._enabled.setChecked(False)
    dialog._work.setValue(45)
    settings = dialog.settings()
    assert (settings.name, settings.google_list_id, settings.google_list_title) == (
        "Final report",
        "L2",
        "Errands",
    )
    assert settings.due is None
    assert (settings.group, settings.work_min, settings.google_task_id) == (None, 45, "t")


def test_google_timer_blank_name_keeps_title(qtbot):
    dialog = _google_dialog(qtbot)
    dialog._name.setText("   ")
    assert dialog.settings().name == "Report"


def test_google_timer_list_missing_from_known_lists_is_still_offered(qtbot):
    dialog = TimerSettingsDialog(GOOGLE_TIMER)
    qtbot.addWidget(dialog)
    assert dialog._list.currentData() == "L1"
    assert dialog.settings().google_list_id == "L1"
