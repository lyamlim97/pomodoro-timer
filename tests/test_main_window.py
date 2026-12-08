from dataclasses import replace
from datetime import date, timedelta

import pytest
from PySide6.QtCore import Qt
from PySide6.QtGui import QColor
from PySide6.QtWidgets import QLabel, QMessageBox, QPushButton, QStyle, QStyleOptionViewItem

from pomodoro.core.google_merge import RemoteList, RemoteTask
from pomodoro.core.settings import TimerSettings
from pomodoro.services.timer_manager import TimerManager
from pomodoro.ui.formatting import format_due
from pomodoro.ui.main_window import MainWindow
from pomodoro.ui.theme import DUE_TODAY, ICON_GRID, MUTED, OVERDUE
from pomodoro.ui.timer_tree import ID_ROLE


@pytest.fixture
def manager(qtbot):
    return TimerManager(
        [TimerSettings(id="a", name="Alpha", work_min=1), TimerSettings(id="b", name="Beta")]
    )


@pytest.fixture
def make_window(qtbot):
    """Builds a MainWindow that pytest-qt closes after the test."""

    def make(manager=None, *args, **kwargs):
        win = MainWindow(TimerManager() if manager is None else manager, *args, **kwargs)
        qtbot.addWidget(win)
        return win

    return make


@pytest.fixture
def window(make_window, manager):
    return make_window(manager, selected_id="b")


def _shape(tree):
    """Each top-level row's first line, with its children's first lines."""
    return [
        (
            tree.topLevelItem(r).text(0).split("\n")[0],
            [
                tree.topLevelItem(r).child(i).text(0).split("\n")[0]
                for i in range(tree.topLevelItem(r).childCount())
            ],
        )
        for r in range(tree.topLevelItemCount())
    ]


def _item_texts(window):
    return [
        window._tree.topLevelItem(row).text(0) for row in range(window._tree.topLevelItemCount())
    ]


def test_sidebar_lists_timers_with_countdown(window):
    assert _item_texts(window) == ["Alpha\n01:00 · Work", "Beta\n25:00 · Work"]


def test_initial_selection(window, manager):
    assert window.selected_id() == "b"
    assert window._view._timer is manager.timer("b")
    assert window._view._name_label.text() == "Beta"


def test_selecting_switches_view(qtbot, window, manager):
    with qtbot.waitSignal(window.selection_changed) as blocker:
        window.select("a")
    assert blocker.args == ["a"]
    assert window._view._timer is manager.timer("a")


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
    assert window._view._name_label.text() == "Gamma"


def test_add_and_remove_rebuild_list(window, manager):
    manager.add(TimerSettings(id="c", name="Charlie"))
    assert [window._tree.topLevelItem(r).data(0, ID_ROLE) for r in range(3)] == ["a", "b", "c"]
    assert window.selected_id() == "b"

    manager.remove("b")
    assert window._tree.topLevelItemCount() == 2
    assert window.selected_id() in ("a", "c")
    assert window._view._timer is manager.timer(window.selected_id())


def test_app_header_shows_on_the_list_page_only(window):
    assert window._list_page.app_title.text() == "Pomodoro"
    assert window._list_page.app_title.isVisibleTo(window)
    window.open_timer("b")
    assert not window._list_page.app_title.isVisibleTo(window)
    window.show_list()
    assert window._list_page.app_title.isVisibleTo(window)


def test_app_header_icon_is_a_whole_multiple_of_the_pixel_grid(window):
    pixmap = window.findChild(QLabel, "appIcon").pixmap()
    assert pixmap.width() % ICON_GRID == 0
    assert pixmap.width() == pixmap.height()


def test_deleting_every_timer_shows_empty_state(window, manager):
    window.open_timer("b")
    manager.remove("a")
    assert window._timer_page.delete_button.isEnabled()
    manager.remove("b")
    assert window.selected_id() is None
    assert not window.is_timer_open()
    assert window._list_page.list_stack.currentWidget() is window._list_page.empty
    assert window._view._timer is None
    for button in (
        window._timer_page.edit_button,
        window._timer_page.duplicate_button,
        window._timer_page.delete_button,
    ):
        assert not button.isEnabled()


def test_adding_after_empty_lists_the_new_timer(window, manager):
    manager.remove("a")
    manager.remove("b")
    manager.add(TimerSettings(id="c", name="Charlie"))
    assert window.selected_id() == "c"
    assert window._list_page.list_stack.currentWidget() is window._list_page.splitter
    assert window._view._timer is manager.timer("c")
    assert window._timer_page.delete_button.isEnabled()


def test_empty_window(qtbot, make_window):
    win = make_window()
    assert win.selected_id() is None
    assert win._list_page.list_stack.currentWidget() is win._list_page.empty
    with qtbot.waitSignal(win.add_requested):
        win._list_page.add_button.click()


def test_signing_in_replaces_empty_card_with_lists(make_window):
    win = make_window()
    win.set_google_enabled(True)
    assert win._list_page.list_stack.currentWidget() is win._list_page.splitter
    win.set_google_enabled(False)
    assert win._list_page.list_stack.currentWidget() is win._list_page.empty


def test_list_settings_button(qtbot, make_window):
    win = make_window()
    gear = next(b for b in win._list_page.findChildren(QPushButton) if b.text() == "⚙")
    with qtbot.waitSignal(win.settings_requested):
        gear.click()


# Navigating between the list and a timer's screen


def test_starts_on_the_list(window):
    assert window._pages.currentWidget() is window._list_page
    assert not window.is_timer_open()
    assert window.selected_id() == "b"  # still highlighted, just not opened


def test_clicking_a_timer_opens_it(qtbot, window, manager):
    with qtbot.waitSignal(window.selection_changed) as blocker:
        window._tree.itemClicked.emit(window._items["a"], 0)
    assert blocker.args == ["a"]
    assert window.is_timer_open()
    assert window._view._timer is manager.timer("a")
    assert window._view._name_label.text() == "Alpha"


def test_enter_opens_the_timer(window):
    window._tree.itemActivated.emit(window._items["a"], 0)
    assert window.is_timer_open()
    assert window.selected_id() == "a"


def _click_row(qtbot, window, timer_id, *, on_tick_box=False):
    """A real mouse click on a timer's row: on its tick box, or in the middle of the row."""
    tree = window._tree
    item = window._items[timer_id]
    rect = tree.visualItemRect(item)
    pos = rect.center()
    if on_tick_box:
        option = QStyleOptionViewItem()
        tree.initViewItemOption(option)
        option.rect = rect
        tree.itemDelegate().initStyleOption(option, tree.indexFromItem(item))
        indicator = QStyle.SubElement.SE_ItemViewItemCheckIndicator
        pos = tree.style().subElementRect(indicator, option, tree).center()
    qtbot.mouseClick(tree.viewport(), Qt.MouseButton.LeftButton, pos=pos)


@pytest.fixture
def shown(qtbot, window):
    window.resize(400, 560)
    window.show()
    qtbot.waitExposed(window)
    return window


def test_mouse_click_on_row_opens_timer(qtbot, shown):
    _click_row(qtbot, shown, "a")
    assert shown.is_timer_open()
    assert shown.selected_id() == "a"


def test_mouse_click_on_tick_box_does_not_open_timer(qtbot, shown):
    with qtbot.waitSignal(shown.done_changed) as blocker:
        _click_row(qtbot, shown, "a", on_tick_box=True)
    assert blocker.args == ["a", True]
    assert not shown.is_timer_open()


def test_running_timer_opens_on_click(qtbot, shown, manager):
    manager.timer("a").start()
    manager.timer("a").tick.emit(59)  # a tick rewrites the row's text (itemChanged) ...
    qtbot.wait(1)  # ... in an earlier pass of the event loop than the click
    _click_row(qtbot, shown, "a")
    assert shown.is_timer_open()
    manager.timer("a").pause()


def test_back_button_and_escape_return_to_the_list(qtbot, window):
    window.open_timer("a")
    window._timer_page.back_button.click()
    assert not window.is_timer_open()
    assert window.selected_id() == "a"

    window.open_timer("a")
    qtbot.keyClick(
        window._timer_page.edit_button, Qt.Key.Key_Escape
    )  # unhandled there, reaches the window
    assert not window.is_timer_open()


def test_removing_the_open_timer_returns_to_the_list(window, manager):
    window.open_timer("a")
    manager.remove("a")
    assert not window.is_timer_open()
    assert window.selected_id() == "b"


def test_opening_an_unknown_timer_does_nothing(window):
    window.open_timer("nope")
    assert not window.is_timer_open()
    assert window.selected_id() == "b"


def test_timer_page_header_acts_on_the_open_timer(qtbot, window, monkeypatch):
    window.open_timer("a")
    with qtbot.waitSignal(window.edit_requested) as blocker:
        window._timer_page.edit_button.click()
    assert blocker.args == ["a"]
    with qtbot.waitSignal(window.duplicate_requested) as blocker:
        window._timer_page.duplicate_button.click()
    assert blocker.args == ["a"]
    monkeypatch.setattr(window, "_confirm_delete", lambda _settings: True)
    with qtbot.waitSignal(window.delete_requested) as blocker:
        window._timer_page.delete_button.click()
    assert blocker.args == ["a"]


def test_menu_open_action(window):
    menu = window._menus.build(window._items["a"])
    _trigger(menu, "Open")
    assert window.is_timer_open()
    assert window.selected_id() == "a"


def test_delete_asks_for_confirmation(qtbot, window, monkeypatch):
    monkeypatch.setattr(window, "_confirm_delete", lambda _name: False)
    with qtbot.assertNotEmitted(window.delete_requested):
        window._timer_page.delete_button.click()
    monkeypatch.setattr(window, "_confirm_delete", lambda _name: True)
    with qtbot.waitSignal(window.delete_requested) as blocker:
        window._timer_page.delete_button.click()
    assert blocker.args == ["b"]


def test_settings_button_requests_global_settings(qtbot, window):
    with (
        qtbot.waitSignal(window.settings_requested) as blocker,
        qtbot.assertNotEmitted(window.edit_requested),
    ):
        window._view.settings_requested.emit()
    assert blocker.args == []


def test_edit_button_emits_selected_id(qtbot, window):
    with (
        qtbot.waitSignal(window.edit_requested) as blocker,
        qtbot.assertNotEmitted(window.settings_requested),
    ):
        window._timer_page.edit_button.click()
    assert blocker.args == ["b"]


def test_double_click_no_longer_edits(qtbot, window):
    with qtbot.assertNotEmitted(window.edit_requested):
        window._tree.itemDoubleClicked.emit(window._tree.topLevelItem(0), 0)


@pytest.fixture
def grouped(make_window):
    manager = TimerManager(
        [
            TimerSettings(id="a", name="Alpha", group="work"),
            TimerSettings(id="b", name="Beta"),
            TimerSettings(id="c", name="Charlie", group="Study"),
            TimerSettings(id="d", name="Delta", group="work"),
        ]
    )
    win = make_window(manager, selected_id="d")
    return win, manager


def test_flat_list_while_no_groups(window):
    assert all(
        window._tree.topLevelItem(r).childCount() == 0
        for r in range(window._tree.topLevelItemCount())
    )


def test_timers_are_grouped_sorted_with_ungrouped_last(grouped):
    window, _ = grouped
    assert _shape(window._tree) == [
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
    assert window._view._timer is manager.timer("d")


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
    assert _shape(window._tree)[0] == ("▸ Study (2)", ["Charlie", "Echo"])


def test_changing_group_moves_timer(grouped):
    window, manager = grouped
    manager.update(replace(manager.settings("b"), group="Study"))
    assert _shape(window._tree) == [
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
    menu = window._menus.build(_timer_item(window, "a"))
    assert window.selected_id() == "a"
    assert _actions(menu) == [
        "Open",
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
    menu = window._menus.build(_timer_item(window, "b"))
    with qtbot.waitSignal(window.move_to_group_requested) as blocker:
        _trigger(menu, "Move to group/Study")
    assert blocker.args == ["b", "Study"]


def test_remove_from_group(qtbot, grouped):
    window, _ = grouped
    menu = window._menus.build(_timer_item(window, "a"))
    with qtbot.waitSignal(window.move_to_group_requested) as blocker:
        _trigger(menu, "Move to group/Remove from group")
    assert blocker.args == ["a", ""]


def test_remove_from_group_disabled_when_ungrouped(grouped):
    window, _ = grouped
    menu = window._menus.build(_timer_item(window, "b"))
    move = next(a.menu() for a in menu.actions() if a.menu())
    remove = next(a for a in move.actions() if a.text() == "Remove from group")
    assert not remove.isEnabled()


def test_move_to_new_group(qtbot, grouped, monkeypatch):
    window, _ = grouped
    monkeypatch.setattr(window._menus, "_ask_group_name", lambda _title, _initial: "Hobby")
    menu = window._menus.build(_timer_item(window, "b"))
    with qtbot.waitSignal(window.move_to_group_requested) as blocker:
        _trigger(menu, "Move to group/New group…")
    assert blocker.args == ["b", "Hobby"]


def test_new_group_cancelled(qtbot, grouped, monkeypatch):
    window, _ = grouped
    monkeypatch.setattr(window._menus, "_ask_group_name", lambda _title, _initial: None)
    menu = window._menus.build(_timer_item(window, "b"))
    with qtbot.assertNotEmitted(window.move_to_group_requested):
        _trigger(menu, "Move to group/New group…")


def test_flat_list_timer_menu_offers_new_group(window):
    menu = window._menus.build(window._tree.topLevelItem(0))
    assert "Move to group/New group…" in _actions(menu)


def test_group_header_menu(qtbot, grouped, monkeypatch):
    window, _ = grouped
    header = window._headers["work"]
    menu = window._menus.build(header)
    assert _actions(menu) == ["Add timer to this group", "Rename group…", "Ungroup"]
    assert window.selected_id() == "d"  # right-clicking a header keeps the selection

    with qtbot.waitSignal(window.add_to_group_requested) as blocker:
        _trigger(menu, "Add timer to this group")
    assert blocker.args == ["work"]

    with qtbot.waitSignal(window.ungroup_requested) as blocker:
        _trigger(menu, "Ungroup")
    assert blocker.args == ["work"]

    monkeypatch.setattr(window._menus, "_ask_group_name", lambda _title, initial: initial.title())
    with qtbot.waitSignal(window.rename_group_requested) as blocker:
        _trigger(menu, "Rename group…")
    assert blocker.args == ["work", "Work"]


def test_rename_to_same_name_does_nothing(qtbot, grouped, monkeypatch):
    window, _ = grouped
    monkeypatch.setattr(window._menus, "_ask_group_name", lambda _title, initial: initial)
    menu = window._menus.build(window._headers["work"])
    with qtbot.assertNotEmitted(window.rename_group_requested):
        _trigger(menu, "Rename group…")


def test_ungrouped_header_and_blank_space_menus(qtbot, grouped):
    window, _ = grouped
    assert _actions(window._menus.build(window._headers[None])) == ["Add timer here"]
    menu = window._menus.build(None)
    assert _actions(menu) == ["Add timer", "Show done timers"]
    with qtbot.waitSignal(window.add_requested):
        _trigger(menu, "Add timer")


def test_menu_delete_targets_right_clicked_timer(qtbot, grouped, monkeypatch):
    window, _ = grouped
    monkeypatch.setattr(window, "_confirm_delete", lambda _name: True)
    menu = window._menus.build(_timer_item(window, "c"))
    with qtbot.waitSignal(window.delete_requested) as blocker:
        _trigger(menu, "Delete…")
    assert blocker.args == ["c"]


# Google Tasks

FUTURE_DUE = (date.today() + timedelta(days=30)).isoformat()  # never overdue, whenever tests run


@pytest.fixture
def with_google(make_window):
    manager = TimerManager(
        [
            TimerSettings(id="a", name="Alpha", group="work"),
            TimerSettings(id="b", name="Beta"),
            TimerSettings(
                id="g1",
                name="Report",
                google_task_id="t1",
                google_list_id="L2",
                google_list_title="Work",
                due=FUTURE_DUE,
            ),
            TimerSettings(
                id="g2",
                name="Milk",
                google_task_id="t2",
                google_list_id="L1",
                google_list_title="Errands",
            ),
        ]
    )
    win = make_window(manager, selected_id="g1")
    return win, manager


def test_google_timers_get_their_own_panel_split_by_list(with_google):
    window, _ = with_google
    assert _shape(window._tree) == [("▾ work (1)", ["Alpha"]), ("▾ Ungrouped (1)", ["Beta"])]
    assert _shape(window._google_tree) == [
        ("▾ Errands (1)", ["Milk"]),
        ("▾ Work (1)", ["Report"]),
    ]


def test_local_list_stays_flat_beside_google_tasks(make_window):
    manager = TimerManager(
        [
            TimerSettings(id="a", name="Alpha"),
            TimerSettings(id="g", name="Task", google_task_id="t", google_list_id="L"),
        ]
    )
    win = make_window(manager)
    assert _shape(win._tree) == [("Alpha", [])]
    assert _shape(win._google_tree) == [("▾ Untitled list (1)", ["Task"])]


def test_google_panel_shown_when_signed_in_or_tasks_exist(window, with_google):
    assert window._list_page.google_panel.isHidden()
    window.set_google_enabled(True)
    assert not window._list_page.google_panel.isHidden()
    google_window, _ = with_google
    assert not google_window._list_page.google_panel.isHidden()


def test_selecting_in_one_list_clears_the_other(with_google):
    window, _ = with_google
    assert window._google_tree.currentItem() is window._items["g1"]
    window._tree.setCurrentItem(window._items["a"])
    assert window.selected_id() == "a"
    assert window._google_tree.currentItem() is None
    window._google_tree.setCurrentItem(window._items["g2"])
    assert window.selected_id() == "g2"
    assert window._tree.currentItem() is None


def test_due_date_in_sidebar_and_view(with_google):
    window, _ = with_google
    label = f"Due {format_due(FUTURE_DUE)}"
    assert window._items["g1"].text(0) == f"Report\n25:00 · Work · {label}"
    assert window._view._due_label.text() == label
    window.select("g2")
    assert window._view._due_label.isHidden()


def test_collapsing_google_list_survives_rebuild(with_google):
    window, manager = with_google
    window._headers[("google", "L1")].setExpanded(False)
    manager.add(TimerSettings(id="c", name="Charlie"))
    assert not window._headers[("google", "L1")].isExpanded()
    assert window._headers[("google", "L2")].isExpanded()


def test_list_rename_rebuilds_header(with_google):
    window, manager = with_google
    manager.update(replace(manager.settings("g2"), google_list_title="Shopping"))
    assert "Shopping (1)" in window._headers[("google", "L1")].text(0)


def test_google_timer_menu(qtbot, with_google):
    window, _ = with_google
    menu = window._menus.build(_timer_item(window, "g2"))
    assert window.selected_id() == "g2"
    assert _actions(menu) == ["Open", "Edit…", "Mark complete", "Delete…"]
    with qtbot.waitSignal(window.complete_requested) as blocker:
        _trigger(menu, "Mark complete")
    assert blocker.args == ["g2"]


def test_google_list_header_and_blank_space_menus(qtbot, with_google):
    window, _ = with_google
    header_menu = window._menus.build(window._headers[("google", "L2")])
    assert _actions(header_menu) == [
        "New task in this list…",
        "Show completed (last 7 days)",
        "Refresh Google Tasks",
    ]
    with qtbot.waitSignal(window.new_task_requested) as blocker:
        _trigger(header_menu, "New task in this list…")
    assert blocker.args == ["L2"]

    blank_menu = window._menus.build(None, window._google_tree)
    assert _actions(blank_menu) == [
        "New task…",
        "Show completed (last 7 days)",
        "Refresh Google Tasks",
    ]
    with qtbot.waitSignal(window.new_task_requested) as blocker:
        _trigger(blank_menu, "New task…")
    assert blocker.args == [""]

    for menu in (header_menu, blank_menu):
        with qtbot.waitSignal(window.refresh_requested):
            _trigger(menu, "Refresh Google Tasks")
    assert _actions(window._menus.build(None, window._tree)) == [
        "Add timer",
        "Show done timers",
    ]


def test_new_task_button(qtbot, with_google):
    window, _ = with_google
    with qtbot.waitSignal(window.new_task_requested) as blocker:
        window._list_page.new_task_button.click()
    assert blocker.args == [""]


def test_empty_google_lists_get_headings(with_google):
    window, _ = with_google
    window.set_google_lists(
        [RemoteList("L1", "Errands"), RemoteList("L2", "Work"), RemoteList("L3", "Someday")]
    )
    assert _shape(window._google_tree) == [
        ("▾ Errands (1)", ["Milk"]),
        ("▾ Someday (0)", []),
        ("▾ Work (1)", ["Report"]),
    ]
    menu = window._menus.build(window._headers[("google", "L3")])
    assert "New task in this list…" in _actions(menu)


def test_overdue_and_today_colouring(make_window):
    today = date.today()
    manager = TimerManager(
        [
            TimerSettings(
                id="late",
                name="Late",
                google_task_id="1",
                google_list_id="L",
                due=(today - timedelta(days=3)).isoformat(),
            ),
            TimerSettings(
                id="now", name="Now", google_task_id="2", google_list_id="L", due=today.isoformat()
            ),
            TimerSettings(
                id="later",
                name="Later",
                google_task_id="3",
                google_list_id="L",
                due=(today + timedelta(days=3)).isoformat(),
            ),
        ]
    )
    win = make_window(manager, selected_id="later")
    late, now, later = (win._items[i] for i in ("late", "now", "later"))
    assert "· Overdue · " in late.text(0)
    assert late.foreground(0).color() == QColor(OVERDUE)
    assert now.text(0).endswith("· Due today")
    assert now.foreground(0).color() == QColor(DUE_TODAY)
    assert "· Due " in later.text(0)
    assert later.data(0, Qt.ItemDataRole.ForegroundRole) is None

    manager.timer("late").start()  # running: the phase colour wins
    assert late.foreground(0).color() != QColor(OVERDUE)
    manager.timer("late").pause()
    assert late.foreground(0).color() == QColor(OVERDUE)


def test_sync_now_button(qtbot, with_google):
    window, _ = with_google
    button = next(
        b for b in window._list_page.google_panel.findChildren(QPushButton) if b.text() == "⟳"
    )
    with qtbot.waitSignal(window.refresh_requested):
        button.click()

    window.set_syncing(True)
    assert button.text() == "…"
    assert not button.isEnabled()
    window.set_syncing(False)
    assert button.text() == "⟳"
    assert button.isEnabled()


def test_duplicate_disabled_for_google_timer(with_google):
    window, _ = with_google
    assert window._timer_page.edit_button.isEnabled()
    assert not window._timer_page.duplicate_button.isEnabled()
    assert window._timer_page.delete_button.isEnabled()
    window.select("a")
    assert (
        window._timer_page.duplicate_button.isEnabled()
        and window._timer_page.delete_button.isEnabled()
    )


SHIPPED = RemoteTask("t9", "L2", "Work", "Shipped")
OLD_LIST = RemoteTask("t8", "L7", "Archive", "Filed")


def test_completed_tasks_show_struck_through_under_their_list(with_google):
    window, _ = with_google
    window.set_completed_tasks([SHIPPED, OLD_LIST])
    assert _shape(window._google_tree) == [
        ("▾ Archive (0)", ["Filed"]),
        ("▾ Errands (1)", ["Milk"]),
        ("▾ Work (1)", ["Report", "Shipped"]),
    ]
    done = window._headers[("google", "L2")].child(1)
    assert done.font(0).strikeOut()
    assert done.checkState(0) == Qt.CheckState.Checked
    assert not done.flags() & Qt.ItemFlag.ItemIsSelectable
    window.set_completed_tasks([])
    assert _shape(window._google_tree)[-1] == ("▾ Work (1)", ["Report"])


def test_clicking_a_completed_task_keeps_the_selection(with_google):
    window, _ = with_google
    window.set_completed_tasks([SHIPPED])
    done = window._headers[("google", "L2")].child(1)
    window._google_tree.setCurrentItem(done)
    window._on_item_clicked(done, 0)
    window._on_item_activated(done, 0)
    assert not window.is_timer_open()
    assert window.selected_id() == "g1"
    assert window._headers[("google", "L2")].isExpanded()


def test_completed_task_menu_reopens(qtbot, with_google):
    window, _ = with_google
    window.set_completed_tasks([SHIPPED])
    menu = window._menus.build(window._headers[("google", "L2")].child(1))
    assert _actions(menu)[0] == "Mark not complete"
    with qtbot.waitSignal(window.reopen_requested) as blocker:
        _trigger(menu, "Mark not complete")
    assert blocker.args == [SHIPPED]


def test_show_completed_button_and_menu(qtbot, with_google):
    window, _ = with_google
    with qtbot.waitSignal(window.show_completed_changed) as blocker:
        window._list_page.show_completed_button.click()
    assert blocker.args == [True]
    menu = window._menus.build(None, window._google_tree)
    action = next(a for a in menu.actions() if a.text() == "Show completed (last 7 days)")
    assert action.isChecked()
    with qtbot.waitSignal(window.show_completed_changed) as blocker:
        action.trigger()
    assert blocker.args == [False]
    with qtbot.assertNotEmitted(window.show_completed_changed):
        window.set_show_completed(True)
    assert window._list_page.show_completed_button.isChecked()


def test_ticking_a_google_task_completes_it_once(qtbot, with_google):
    window, manager = with_google
    item = window._items["g2"]
    assert item.checkState(0) == Qt.CheckState.Unchecked
    with qtbot.waitSignal(window.complete_requested) as blocker:
        item.setCheckState(0, Qt.CheckState.Checked)
    assert blocker.args == ["g2"]
    with qtbot.assertNotEmitted(window.complete_requested):
        manager.update(replace(manager.settings("g2"), work_min=30))  # text refresh, no re-send
    manager.add(TimerSettings(id="c", name="Charlie"))  # a rebuild keeps the tick
    assert window._items["g2"].checkState(0) == Qt.CheckState.Checked


def test_reset_task_ticks_after_google_refuses(with_google):
    window, _ = with_google
    window.set_completed_tasks([SHIPPED])
    window._items["g2"].setCheckState(0, Qt.CheckState.Checked)
    window._headers[("google", "L2")].child(1).setCheckState(0, Qt.CheckState.Unchecked)
    window.reset_task_ticks()
    assert window._items["g2"].checkState(0) == Qt.CheckState.Unchecked
    assert window._headers[("google", "L2")].child(1).checkState(0) == Qt.CheckState.Checked


def test_unticking_a_completed_task_reopens_it(qtbot, with_google):
    window, manager = with_google
    window.set_completed_tasks([SHIPPED])
    done = window._headers[("google", "L2")].child(1)
    with qtbot.waitSignal(window.reopen_requested) as blocker:
        done.setCheckState(0, Qt.CheckState.Unchecked)
    assert blocker.args == [SHIPPED]


def test_completed_task_shows_ticked_after_its_timer_goes(with_google):
    window, manager = with_google
    window._items["g2"].setCheckState(0, Qt.CheckState.Checked)
    manager.remove("g2")  # Google confirmed
    window.set_completed_tasks([RemoteTask("t2", "L1", "Errands", "Milk")])
    assert window._headers[("google", "L1")].child(0).checkState(0) == Qt.CheckState.Checked


def test_ticking_a_local_timer_marks_it_done(qtbot, with_google):
    window, manager = with_google
    item = window._items["a"]
    assert item.checkState(0) == Qt.CheckState.Unchecked
    with qtbot.waitSignal(window.done_changed) as blocker:
        item.setCheckState(0, Qt.CheckState.Checked)
    assert blocker.args == ["a", True]


def test_done_local_timer_is_struck_through(qtbot, with_google):
    window, manager = with_google
    window._list_page.show_done_button.setChecked(True)
    manager.update(replace(manager.settings("a"), done=True))
    item = window._items["a"]
    assert item.checkState(0) == Qt.CheckState.Checked
    assert item.font(0).strikeOut()
    assert item.foreground(0).color() == QColor(MUTED)
    with qtbot.waitSignal(window.done_changed) as blocker:
        item.setCheckState(0, Qt.CheckState.Unchecked)
    assert blocker.args == ["a", False]
    manager.update(replace(manager.settings("a"), done=False))
    assert not window._items["a"].font(0).strikeOut()
    with qtbot.assertNotEmitted(window.done_changed):
        manager.update(replace(manager.settings("a"), work_min=30))  # text refresh only


def test_done_timers_hidden_until_shown(qtbot, with_google):
    window, manager = with_google
    window.select("a")
    manager.update(replace(manager.settings("a"), done=True))
    assert "a" not in window._items
    assert _shape(window._tree) == [("Beta", [])]  # the emptied "work" group goes too
    assert window.selected_id() != "a"

    with qtbot.waitSignal(window.show_done_changed) as blocker:
        window._list_page.show_done_button.click()
    assert blocker.args == [True]
    assert _shape(window._tree) == [("▾ work (1)", ["Alpha"]), ("▾ Ungrouped (1)", ["Beta"])]

    menu = window._menus.build(None, window._tree)
    action = next(a for a in menu.actions() if a.text() == "Show done timers")
    assert action.isChecked()
    action.trigger()
    assert not window.shows_done()
    assert "a" not in window._items


def test_undone_timer_reappears(with_google):
    window, manager = with_google
    manager.update(replace(manager.settings("a"), done=True))
    manager.update(replace(manager.settings("a"), done=False))
    assert "a" in window._items


def test_show_done_from_constructor(make_window):
    manager = TimerManager([TimerSettings(id="a", name="Alpha", done=True)])
    win = make_window(manager, "a", show_done=True)
    assert win.shows_done()
    assert win.selected_id() == "a"


def test_google_task_can_be_deleted_not_duplicated(qtbot, with_google, monkeypatch):
    window, _ = with_google
    window.select("g2")
    assert window._timer_page.delete_button.isEnabled()
    assert not window._timer_page.duplicate_button.isEnabled()

    asked = []

    def question(_parent, title, text):
        asked.append((title, text))
        return QMessageBox.StandardButton.Yes

    monkeypatch.setattr(QMessageBox, "question", question)
    with qtbot.waitSignal(window.delete_requested) as blocker:
        window._timer_page.delete_button.click()
    assert blocker.args == ["g2"]
    assert asked == [
        (
            "Delete task",
            "Delete the task “Milk” from Google Tasks? This also deletes it in Google.",
        )
    ]

    window.select("b")
    asked.clear()
    window._timer_page.delete_button.click()
    assert asked == [("Delete timer", 'Delete the timer "Beta"?')]


def test_backspace_also_returns_to_the_list(qtbot, window):
    window.open_timer("a")
    qtbot.keyClick(window._timer_page.edit_button, Qt.Key.Key_Backspace)
    assert not window.is_timer_open()


def test_mouse_back_button_returns_to_the_list(qtbot, window):
    window.open_timer("a")
    qtbot.mouseClick(window._timer_page.edit_button, Qt.MouseButton.BackButton)
    assert not window.is_timer_open()
    assert window.selected_id() == "a"


def test_back_keys_do_nothing_on_the_list(qtbot, window):
    qtbot.keyClick(window._tree, Qt.Key.Key_Backspace)
    qtbot.mouseClick(window._tree.viewport(), Qt.MouseButton.BackButton)
    assert not window.is_timer_open()


def test_window_geometry_is_restored(qtbot, make_window, manager):
    first = make_window(manager)
    first.resize(450, 610)
    first.show()
    qtbot.waitExposed(first)
    saved = first.saved_geometry()

    second = make_window(manager)
    assert second.restore_saved_geometry(saved)
    assert second.size() == first.size()


@pytest.mark.parametrize("text", ["", "not geometry", "AAAA"])
def test_unusable_geometry_is_ignored(make_window, manager, text):
    win = make_window(manager)
    assert not win.restore_saved_geometry(text)
