from typing import TYPE_CHECKING

from PySide6.QtWidgets import QInputDialog, QMenu, QTreeWidget, QTreeWidgetItem

from pomodoro.services.timer_manager import TimerManager
from pomodoro.ui import timer_tree
from pomodoro.ui.pages import SHOW_COMPLETED_LABEL, SHOW_DONE_LABEL, ListPage
from pomodoro.ui.timer_tree import HeaderKey

if TYPE_CHECKING:
    from pomodoro.ui.main_window import MainWindow


class ContextMenus:
    """Builds the right-click menu for whatever was clicked in either list."""

    def __init__(self, window: "MainWindow", manager: TimerManager, page: ListPage) -> None:
        self._window = window
        self._manager = manager
        self._page = page

    def build(self, item: QTreeWidgetItem | None, tree: QTreeWidget | None = None) -> QMenu:
        window = self._window
        menu = QMenu(window)
        task = None if item is None else timer_tree.completed_task_of(item)
        timer_id = None if item is None else timer_tree.timer_id_of(item)
        if item is None and tree is self._page.google_tree:
            menu.addAction("New task…", lambda: window.new_task_requested.emit(""))
            self._add_google_view_actions(menu)
        elif item is None:
            menu.addAction("Add timer", window.add_requested.emit)
            menu.addSeparator()
            show = menu.addAction(SHOW_DONE_LABEL, lambda *_: self._page.show_done_button.toggle())
            show.setCheckable(True)
            show.setChecked(window.shows_done())
        elif task is not None:
            menu.addAction("Mark not complete", lambda: window.reopen_requested.emit(task))
            self._add_google_view_actions(menu)
        elif timer_tree.is_header(item):
            self._add_group_actions(menu, timer_tree.key_of(item))
        elif self._manager.settings(timer_id).is_google:
            self._add_google_timer_actions(menu, timer_id)
        else:
            self._add_timer_actions(menu, timer_id)
        return menu

    def _add_google_timer_actions(self, menu: QMenu, timer_id: str) -> None:
        window = self._window
        window.select(timer_id)
        menu.addAction("Open", lambda: window.open_timer(timer_id))
        menu.addAction("Edit…", lambda: window.edit_requested.emit(timer_id))
        menu.addAction("Mark complete", lambda: window.complete_requested.emit(timer_id))
        menu.addSeparator()
        menu.addAction("Delete…", window.delete_selected)

    def _add_google_view_actions(self, menu: QMenu) -> None:
        button = self._page.show_completed_button
        menu.addSeparator()
        show = menu.addAction(SHOW_COMPLETED_LABEL, lambda *_: button.toggle())
        show.setCheckable(True)
        show.setChecked(button.isChecked())
        menu.addAction("Refresh Google Tasks", self._window.refresh_requested.emit)

    def _add_group_actions(self, menu: QMenu, key: HeaderKey) -> None:
        window = self._window
        if isinstance(key, tuple):
            list_id = key[1]
            menu.addAction(
                "New task in this list…", lambda: window.new_task_requested.emit(list_id)
            )
            self._add_google_view_actions(menu)
            return
        if key is None:  # the "Ungrouped" header
            menu.addAction("Add timer here", window.add_requested.emit)
            return
        menu.addAction("Add timer to this group", lambda: window.add_to_group_requested.emit(key))
        menu.addAction("Rename group…", lambda: self._rename_group(key))
        menu.addAction("Ungroup", lambda: window.ungroup_requested.emit(key))

    def _add_timer_actions(self, menu: QMenu, timer_id: str) -> None:
        window = self._window
        window.select(timer_id)
        current = self._manager.settings(timer_id).group
        groups = self._manager.groups()
        menu.addAction("Open", lambda: window.open_timer(timer_id))
        menu.addAction("Edit…", lambda: window.edit_requested.emit(timer_id))
        menu.addAction("Duplicate", lambda: window.duplicate_requested.emit(timer_id))

        move = menu.addMenu("Move to group")
        for group in groups:
            action = move.addAction(
                group, lambda *_, g=group: window.move_to_group_requested.emit(timer_id, g)
            )
            action.setCheckable(True)
            action.setChecked(group == current)
        if groups:
            move.addSeparator()
        move.addAction("New group…", lambda: self._move_to_new_group(timer_id))
        remove = move.addAction(
            "Remove from group", lambda: window.move_to_group_requested.emit(timer_id, "")
        )
        remove.setEnabled(current is not None)

        menu.addSeparator()
        menu.addAction("Delete…", window.delete_selected)

    def _move_to_new_group(self, timer_id: str) -> None:
        name = self._ask_group_name("New group", "")
        if name:
            self._window.move_to_group_requested.emit(timer_id, name)

    def _rename_group(self, old: str) -> None:
        name = self._ask_group_name("Rename group", old)
        if name and name != old:
            self._window.rename_group_requested.emit(old, name)

    def _ask_group_name(self, title: str, initial: str) -> str | None:
        text, ok = QInputDialog.getText(self._window, title, "Group name:", text=initial)
        return text.strip() if ok and text.strip() else None
