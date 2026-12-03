from dataclasses import replace

import pytest
from PySide6.QtCore import Qt
from PySide6.QtWidgets import QPushButton

from pomodoro.core.settings import TimerSettings
from pomodoro.services.timer_manager import TimerManager
from pomodoro.ui.main_window import ID_ROLE, MainWindow


@pytest.fixture(autouse=True)
def no_debug_seconds(monkeypatch):
    monkeypatch.delenv("POMODORO_DEBUG_SECONDS", raising=False)


@pytest.fixture
def manager(qtbot):
    return TimerManager(
        [TimerSettings(id="a", name="Alpha", work_min=1), TimerSettings(id="b", name="Beta")]
    )


@pytest.fixture
def window(qtbot, manager):
    win = MainWindow(manager, selected_id="b")
    qtbot.addWidget(win)
    return win


def _item_texts(window):
    return [
        window._tree.topLevelItem(row).text(0) for row in range(window._tree.topLevelItemCount())
    ]


def test_sidebar_lists_timers_with_countdown(window):
    assert _item_texts(window) == ["Alpha\n01:00 · Work", "Beta\n25:00 · Work"]


def test_initial_selection(window, manager):
    assert window.selected_id() == "b"
    assert window.view._timer is manager.timer("b")
    assert window.view._name_label.text() == "Beta"


def test_selecting_switches_view(qtbot, window, manager):
    with qtbot.waitSignal(window.selection_changed) as blocker:
        window.select("a")
    assert blocker.args == ["a"]
    assert window.view._timer is manager.timer("a")


def test_running_timer_is_marked(window, manager):
    manager.timer("a").start()
    assert window._tree.topLevelItem(0).text(0).startswith("▶ Alpha")
    manager.timer("b").start()
    assert window._tree.topLevelItem(0).text(0).startswith("Alpha")
    assert window._tree.topLevelItem(1).text(0).startswith("▶ Beta")
    manager.timer("b").pause()


def test_rename_updates_sidebar_and_view(window, manager):
    manager.update(replace(manager.settings("b"), name="Gamma"))
    assert window._tree.topLevelItem(1).text(0).startswith("Gamma")
    assert window.view._name_label.text() == "Gamma"


def test_add_and_remove_rebuild_list(window, manager):
    manager.add(TimerSettings(id="c", name="Charlie"))
    assert [window._tree.topLevelItem(r).data(0, ID_ROLE) for r in range(3)] == ["a", "b", "c"]
    assert window.selected_id() == "b"

    manager.remove("b")
    assert window._tree.topLevelItemCount() == 2
    assert window.selected_id() in ("a", "c")
    assert window.view._timer is manager.timer(window.selected_id())


def test_deleting_every_timer_shows_empty_state(window, manager):
    manager.remove("a")
    assert window._delete_button.isEnabled()
    manager.remove("b")
    assert window.selected_id() is None
    assert window._stack.currentWidget() is window._empty
    assert window.view._timer is None
    for button in (window._edit_button, window._duplicate_button, window._delete_button):
        assert not button.isEnabled()


def test_adding_after_empty_shows_the_new_timer(qtbot, window, manager):
    manager.remove("a")
    manager.remove("b")
    manager.add(TimerSettings(id="c", name="Charlie"))
    assert window.selected_id() == "c"
    assert window._stack.currentWidget() is window.view
    assert window.view._timer is manager.timer("c")
    assert window._delete_button.isEnabled()


def test_empty_window(qtbot):
    win = MainWindow(TimerManager())
    qtbot.addWidget(win)
    assert win.selected_id() is None
    assert win._stack.currentWidget() is win._empty
    with qtbot.waitSignal(win.add_requested):
        win._empty_add_button.click()


def test_empty_state_settings_button(qtbot):
    win = MainWindow(TimerManager())
    qtbot.addWidget(win)
    gear = next(b for b in win._empty.findChildren(QPushButton) if b.text() == "⚙")
    with qtbot.waitSignal(win.settings_requested):
        gear.click()


def test_delete_asks_for_confirmation(qtbot, window, monkeypatch):
    monkeypatch.setattr(window, "_confirm_delete", lambda _name: False)
    with qtbot.assertNotEmitted(window.delete_requested):
        window._delete_button.click()
    monkeypatch.setattr(window, "_confirm_delete", lambda _name: True)
    with qtbot.waitSignal(window.delete_requested) as blocker:
        window._delete_button.click()
    assert blocker.args == ["b"]


def test_settings_button_requests_global_settings(qtbot, window):
    with (
        qtbot.waitSignal(window.settings_requested) as blocker,
        qtbot.assertNotEmitted(window.edit_requested),
    ):
        window.view.settings_requested.emit()
    assert blocker.args == []


def test_edit_button_emits_selected_id(qtbot, window):
    with (
        qtbot.waitSignal(window.edit_requested) as blocker,
        qtbot.assertNotEmitted(window.settings_requested),
    ):
        window._edit_button.click()
    assert blocker.args == ["b"]


def test_double_click_edits_that_timer(qtbot, window):
    with qtbot.waitSignal(window.edit_requested) as blocker:
        window._tree.itemDoubleClicked.emit(window._tree.topLevelItem(0), 0)
    assert blocker.args == ["a"]


@pytest.fixture
def grouped(qtbot):
    manager = TimerManager(
        [
            TimerSettings(id="a", name="Alpha", group="work"),
            TimerSettings(id="b", name="Beta"),
            TimerSettings(id="c", name="Charlie", group="Study"),
            TimerSettings(id="d", name="Delta", group="work"),
        ]
    )
    win = MainWindow(manager, selected_id="d")
    qtbot.addWidget(win)
    return win, manager


def _tree_shape(window):
    shape = []
    for row in range(window._tree.topLevelItemCount()):
        top = window._tree.topLevelItem(row)
        children = [top.child(i).text(0).split("\n")[0] for i in range(top.childCount())]
        shape.append((top.text(0).split("\n")[0], children))
    return shape


def test_flat_list_while_no_groups(window):
    assert all(
        window._tree.topLevelItem(r).childCount() == 0
        for r in range(window._tree.topLevelItemCount())
    )


def test_timers_are_grouped_sorted_with_ungrouped_last(grouped):
    window, _ = grouped
    assert _tree_shape(window) == [
        ("▾ Study (1)", ["Charlie"]),
        ("▾ work (2)", ["Alpha", "Delta"]),
        ("▾ Ungrouped (1)", ["Beta"]),
    ]


def test_group_headers_are_not_selectable(grouped):
    window, _ = grouped
    header = window._tree.topLevelItem(0)
    assert not header.flags() & Qt.ItemFlag.ItemIsSelectable
    window._tree.setCurrentItem(header)
    assert window.selected_id() == "d"


def test_clicking_header_collapses_and_expands(grouped):
    window, _ = grouped
    header = window._tree.topLevelItem(1)
    window._tree.itemClicked.emit(header, 0)
    assert not header.isExpanded()
    assert header.text(0) == "▸ work (2)"
    window._tree.itemClicked.emit(header, 0)
    assert header.isExpanded()


def test_collapsing_keeps_selected_timer_shown(grouped):
    window, manager = grouped
    window._tree.topLevelItem(1).setExpanded(False)
    assert window.selected_id() == "d"
    assert window.view._timer is manager.timer("d")


def test_collapsed_group_shows_running_marker(grouped):
    window, manager = grouped
    header = window._tree.topLevelItem(1)
    header.setExpanded(False)
    manager.timer("a").start()
    assert header.text(0) == "▸ work (2) ▶"
    manager.timer("a").pause()
    assert header.text(0) == "▸ work (2)"


def test_collapsed_state_survives_rebuild(grouped):
    window, manager = grouped
    window._tree.topLevelItem(0).setExpanded(False)  # Study
    manager.add(TimerSettings(id="e", name="Echo", group="Study"))
    assert _tree_shape(window)[0] == ("▸ Study (2)", ["Charlie", "Echo"])


def test_changing_group_moves_timer(grouped):
    window, manager = grouped
    manager.update(replace(manager.settings("b"), group="Study"))
    assert _tree_shape(window) == [
        ("▾ Study (2)", ["Beta", "Charlie"]),
        ("▾ work (2)", ["Alpha", "Delta"]),
    ]
    assert window.selected_id() == "d"


def test_selecting_timer_in_collapsed_group_expands_it(grouped):
    window, _ = grouped
    window._tree.topLevelItem(0).setExpanded(False)
    window.select("c")
    assert window._tree.topLevelItem(0).isExpanded()
    assert window.selected_id() == "c"


def test_double_click_header_does_not_edit(qtbot, grouped):
    window, _ = grouped
    with qtbot.assertNotEmitted(window.edit_requested):
        window._tree.itemDoubleClicked.emit(window._tree.topLevelItem(0), 0)


def _actions(menu):
    """Action texts, with submenu actions as 'Submenu/Action'."""
    texts = []
    for action in menu.actions():
        if action.isSeparator():
            continue
        if action.menu():
            texts += [f"{action.text()}/{a.text()}" for a in action.menu().actions() if a.text()]
        else:
            texts.append(action.text())
    return texts


def _trigger(menu, path):
    parts = path.split("/")
    for action in menu.actions():
        if action.text() == parts[0]:
            if len(parts) == 1:
                action.trigger()
                return
            return _trigger(action.menu(), "/".join(parts[1:]))
    raise AssertionError(f"no action {path!r} in {_actions(menu)}")


def _timer_item(window, timer_id):
    return window._items[timer_id]


def test_timer_menu_lists_groups_and_selects_timer(grouped):
    window, _ = grouped
    menu = window._build_context_menu(_timer_item(window, "a"))
    assert window.selected_id() == "a"
    assert _actions(menu) == [
        "Edit…",
        "Duplicate",
        "Move to group/Study",
        "Move to group/work",
        "Move to group/New group…",
        "Move to group/Remove from group",
        "Delete…",
    ]
    move = next(a.menu() for a in menu.actions() if a.menu())
    checked = [a.text() for a in move.actions() if a.isChecked()]
    assert checked == ["work"]


def test_move_to_existing_group(qtbot, grouped):
    window, _ = grouped
    menu = window._build_context_menu(_timer_item(window, "b"))
    with qtbot.waitSignal(window.move_to_group_requested) as blocker:
        _trigger(menu, "Move to group/Study")
    assert blocker.args == ["b", "Study"]


def test_remove_from_group(qtbot, grouped):
    window, _ = grouped
    menu = window._build_context_menu(_timer_item(window, "a"))
    with qtbot.waitSignal(window.move_to_group_requested) as blocker:
        _trigger(menu, "Move to group/Remove from group")
    assert blocker.args == ["a", ""]


def test_remove_from_group_disabled_when_ungrouped(grouped):
    window, _ = grouped
    menu = window._build_context_menu(_timer_item(window, "b"))
    move = next(a.menu() for a in menu.actions() if a.menu())
    remove = next(a for a in move.actions() if a.text() == "Remove from group")
    assert not remove.isEnabled()


def test_move_to_new_group(qtbot, grouped, monkeypatch):
    window, _ = grouped
    monkeypatch.setattr(window, "_ask_group_name", lambda _title, _initial: "Hobby")
    menu = window._build_context_menu(_timer_item(window, "b"))
    with qtbot.waitSignal(window.move_to_group_requested) as blocker:
        _trigger(menu, "Move to group/New group…")
    assert blocker.args == ["b", "Hobby"]


def test_new_group_cancelled(qtbot, grouped, monkeypatch):
    window, _ = grouped
    monkeypatch.setattr(window, "_ask_group_name", lambda _title, _initial: None)
    menu = window._build_context_menu(_timer_item(window, "b"))
    with qtbot.assertNotEmitted(window.move_to_group_requested):
        _trigger(menu, "Move to group/New group…")


def test_flat_list_timer_menu_offers_new_group(window):
    menu = window._build_context_menu(window._tree.topLevelItem(0))
    assert "Move to group/New group…" in _actions(menu)


def test_group_header_menu(qtbot, grouped, monkeypatch):
    window, _ = grouped
    header = window._headers["work"]
    menu = window._build_context_menu(header)
    assert _actions(menu) == ["Add timer to this group", "Rename group…", "Ungroup"]
    assert window.selected_id() == "d"  # right-clicking a header keeps the selection

    with qtbot.waitSignal(window.add_to_group_requested) as blocker:
        _trigger(menu, "Add timer to this group")
    assert blocker.args == ["work"]

    with qtbot.waitSignal(window.ungroup_requested) as blocker:
        _trigger(menu, "Ungroup")
    assert blocker.args == ["work"]

    monkeypatch.setattr(window, "_ask_group_name", lambda _title, initial: initial.title())
    with qtbot.waitSignal(window.rename_group_requested) as blocker:
        _trigger(menu, "Rename group…")
    assert blocker.args == ["work", "Work"]


def test_rename_to_same_name_does_nothing(qtbot, grouped, monkeypatch):
    window, _ = grouped
    monkeypatch.setattr(window, "_ask_group_name", lambda _title, initial: initial)
    menu = window._build_context_menu(window._headers["work"])
    with qtbot.assertNotEmitted(window.rename_group_requested):
        _trigger(menu, "Rename group…")


def test_ungrouped_header_and_blank_space_menus(qtbot, grouped):
    window, _ = grouped
    assert _actions(window._build_context_menu(window._headers[None])) == ["Add timer here"]
    menu = window._build_context_menu(None)
    assert _actions(menu) == ["Add timer"]
    with qtbot.waitSignal(window.add_requested):
        _trigger(menu, "Add timer")


def test_menu_delete_targets_right_clicked_timer(qtbot, grouped, monkeypatch):
    window, _ = grouped
    monkeypatch.setattr(window, "_confirm_delete", lambda _name: True)
    menu = window._build_context_menu(_timer_item(window, "c"))
    with qtbot.waitSignal(window.delete_requested) as blocker:
        _trigger(menu, "Delete…")
    assert blocker.args == ["c"]
