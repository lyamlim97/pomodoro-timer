from pomodoro.core.google_merge import RemoteList
from pomodoro.ui.new_task_dialog import NewTaskDialog

LISTS = (RemoteList("L1", "Errands"), RemoteList("L2", "Work"))


def _dialog(qtbot, default_list_id=""):
    dialog = NewTaskDialog(LISTS, default_list_id)
    qtbot.addWidget(dialog)
    return dialog


def test_create_disabled_until_title_entered(qtbot):
    dialog = _dialog(qtbot)
    assert not dialog._ok.isEnabled()
    dialog._title.setText("   ")
    assert not dialog._ok.isEnabled()
    dialog._title.setText(" Buy milk ")
    assert dialog._ok.isEnabled()
    assert dialog.title() == "Buy milk"


def test_default_list_preselected(qtbot):
    assert _dialog(qtbot).task_list() == LISTS[0]
    assert _dialog(qtbot, "L2").task_list() == LISTS[1]
    assert _dialog(qtbot, "missing").task_list() == LISTS[0]


def test_due_is_optional(qtbot):
    dialog = _dialog(qtbot)
    assert dialog.due() is None
    dialog._due.set_value("2026-12-24")
    assert dialog.due() == "2026-12-24"
