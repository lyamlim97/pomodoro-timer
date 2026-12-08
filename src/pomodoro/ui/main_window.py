from collections.abc import Iterable
from datetime import datetime, time, timedelta

from PySide6.QtCore import QByteArray, QPoint, QSignalBlocker, Qt, QTimer, Signal, SignalInstance
from PySide6.QtGui import QKeyEvent, QMouseEvent
from PySide6.QtWidgets import QMainWindow, QMessageBox, QStackedWidget, QTreeWidgetItem

from pomodoro.core.google_merge import RemoteList, RemoteTask
from pomodoro.core.settings import TimerSettings
from pomodoro.services.timer_manager import TimerManager
from pomodoro.ui import timer_tree
from pomodoro.ui.context_menus import ContextMenus
from pomodoro.ui.pages import ListPage, TimerPage
from pomodoro.ui.timer_tree import GOOGLE, HeaderKey, TimerTree

MIN_WIDTH = 320
MIN_HEIGHT = 420
BACK_KEYS = (Qt.Key.Key_Escape, Qt.Key.Key_Backspace)  # leave a timer's screen for the list


class MainWindow(QMainWindow):
    settings_requested = Signal()  # settings shared by all timers
    edit_requested = Signal(str)  # one timer's settings
    add_requested = Signal()
    add_to_group_requested = Signal(str)  # group name
    move_to_group_requested = Signal(str, str)  # timer id, group name ("" = no group)
    rename_group_requested = Signal(str, str)  # old name, new name
    ungroup_requested = Signal(str)  # group name
    duplicate_requested = Signal(str)
    delete_requested = Signal(str)
    complete_requested = Signal(str)  # a Google task's timer id
    done_changed = Signal(str, bool)  # a local timer ticked off, or not
    refresh_requested = Signal()  # re-sync Google Tasks
    new_task_requested = Signal(str)  # Google list id ("" = no preference)
    reopen_requested = Signal(object)  # a completed RemoteTask to mark not done
    show_completed_changed = Signal(bool)
    show_done_changed = Signal(bool)  # local timers ticked off: shown or hidden
    selection_changed = Signal(str)

    def __init__(
        self, manager: TimerManager, selected_id: str | None = None, show_done: bool = False
    ) -> None:
        super().__init__()
        self._manager = manager
        self._selected_id: str | None = None
        self._google_enabled = False
        self._items: dict[str, QTreeWidgetItem] = {}
        self._headers: dict[HeaderKey, QTreeWidgetItem] = {}
        self._list_titles: dict[str, str] = {}
        self._google_lists: dict[str, str] = {}  # every known Google list: id -> title
        self._completed: tuple[RemoteTask, ...] = ()
        # Google task ids whose tick box was clicked, while Google is asked to follow:
        self._completing: set[str] = set()  # ticked open tasks
        self._reopening: set[str] = set()  # unticked completed tasks
        self._collapsed: set[HeaderKey] = set()
        # The item whose tick box (or text) changed in the event being handled: a click
        # that ticks a timer must not open it.
        self._just_changed: QTreeWidgetItem | None = None
        self.setWindowTitle("Pomodoro")

        # The list fills the window; clicking a timer swaps in its screen.
        self._list_page = ListPage()
        self._timer_page = TimerPage()
        self._tree = self._list_page.tree
        self._google_tree = self._list_page.google_tree
        self._view = self._timer_page.view
        self._menus = ContextMenus(self, manager, self._list_page)
        self._connect_pages(show_done)
        for tree in (self._tree, self._google_tree):
            self._connect_tree(tree)

        self._pages = QStackedWidget()
        self._pages.addWidget(self._list_page)
        self._pages.addWidget(self._timer_page)
        # Each page pads itself, so the app header can sit nearer the corner.
        self.setCentralWidget(self._pages)
        self.setMinimumSize(MIN_WIDTH, MIN_HEIGHT)
        self.statusBar().setVisible(False)
        self.statusBar().messageChanged.connect(
            lambda text: self.statusBar().setVisible(bool(text))
        )

        manager.timers_changed.connect(self._rebuild_list)
        manager.timer_changed.connect(self._refresh_item)
        self._selected_id = selected_id
        self._rebuild_list()

        self._midnight = QTimer(self)
        self._midnight.setSingleShot(True)
        self._midnight.timeout.connect(self._on_midnight)
        self._schedule_midnight()

    def _connect_pages(self, show_done: bool) -> None:
        page = self._list_page
        page.sync_button.clicked.connect(self.refresh_requested)
        page.new_task_button.clicked.connect(lambda: self.new_task_requested.emit(""))
        page.show_done_button.setChecked(show_done)
        page.show_done_button.toggled.connect(self._on_show_done_toggled)
        page.show_completed_button.toggled.connect(self.show_completed_changed)
        page.add_button.clicked.connect(self.add_requested)
        page.settings_button.clicked.connect(self.settings_requested)

        timer_page = self._timer_page
        timer_page.view.settings_requested.connect(self.settings_requested)
        timer_page.back_button.clicked.connect(self.show_list)
        timer_page.edit_button.clicked.connect(lambda: self._emit_for_selected(self.edit_requested))
        timer_page.duplicate_button.clicked.connect(
            lambda: self._emit_for_selected(self.duplicate_requested)
        )
        timer_page.delete_button.clicked.connect(self.delete_selected)

    def _connect_tree(self, tree: TimerTree) -> None:
        tree.customContextMenuRequested.connect(lambda pos: self._on_context_menu(tree, pos))
        tree.currentItemChanged.connect(self._on_current_item_changed)
        tree.itemClicked.connect(self._on_item_clicked)
        tree.itemActivated.connect(self._on_item_activated)  # Enter on the current item
        tree.itemExpanded.connect(lambda item: self._on_group_toggled(item, expanded=True))
        tree.itemCollapsed.connect(lambda item: self._on_group_toggled(item, expanded=False))
        tree.itemChanged.connect(self._on_item_changed)

    # Public API

    def selected_id(self) -> str | None:
        return self._selected_id

    def select(self, timer_id: str) -> None:
        item = self._items.get(timer_id)
        if item is None:
            return
        self._selected_id = timer_id
        if item.parent() is not None:
            item.parent().setExpanded(True)
        self._set_current(item)
        self._sync_view()

    def open_timer(self, timer_id: str) -> None:
        """Select the timer and show its screen in place of the list."""
        if timer_id not in self._items:
            return
        self.select(timer_id)
        self._pages.setCurrentWidget(self._timer_page)

    def show_list(self) -> None:
        self._pages.setCurrentWidget(self._list_page)

    def is_timer_open(self) -> bool:
        return self._pages.currentWidget() is self._timer_page

    def set_google_enabled(self, enabled: bool) -> None:
        """Whether the user is signed in to Google; the Google Tasks panel shows while they are."""
        self._google_enabled = enabled
        self._update_sections()

    def set_google_lists(self, lists: Iterable[RemoteList]) -> None:
        """Every Google list, so empty lists get a heading too (and can take a new task)."""
        google_lists = {remote.list_id: remote.title for remote in lists}
        if google_lists != self._google_lists:
            self._google_lists = google_lists
            self._rebuild_list()

    def set_completed_tasks(self, tasks: Iterable[RemoteTask]) -> None:
        """Recently completed tasks, shown struck through under their list."""
        completed = tuple(tasks)
        if completed != self._completed:
            self._completed = completed
            self._rebuild_list()

    def completed_tasks(self) -> tuple[RemoteTask, ...]:
        return self._completed

    def shows_done(self) -> bool:
        return self._list_page.show_done_button.isChecked()

    def set_show_completed(self, show: bool) -> None:
        button = self._list_page.show_completed_button
        with QSignalBlocker(button):
            button.setChecked(show)

    def reset_task_ticks(self) -> None:
        """Put every tick box back as Google has it, e.g. after Google refused a change."""
        if self._completing or self._reopening:
            self._completing.clear()
            self._reopening.clear()
            self._rebuild_list()

    def set_syncing(self, syncing: bool) -> None:
        self._list_page.set_syncing(syncing)

    def show_status(self, message: str, timeout_ms: int = 10_000) -> None:
        self.statusBar().showMessage(message, timeout_ms)

    def delete_selected(self) -> None:
        """Ask, then request deleting the selected timer."""
        timer_id = self._selected_id
        if timer_id is not None and self._confirm_delete(self._manager.settings(timer_id)):
            self.delete_requested.emit(timer_id)

    def saved_geometry(self) -> str:
        """The window's size and position, as text for the settings file."""
        return bytes(self.saveGeometry().toBase64().data()).decode("ascii")

    def restore_saved_geometry(self, text: str) -> bool:
        """Put the window back as `saved_geometry` left it; False if `text` is not usable."""
        if not text:
            return False
        return self.restoreGeometry(QByteArray.fromBase64(text.encode()))

    # Events

    def keyPressEvent(self, event: QKeyEvent) -> None:  # noqa: N802 (Qt override)
        if event.key() in BACK_KEYS and self.is_timer_open():
            self.show_list()  # like the ← Back button
            return
        super().keyPressEvent(event)

    def mousePressEvent(self, event: QMouseEvent) -> None:  # noqa: N802 (Qt override)
        # Buttons and the ring ignore all but the left button, so a back press reaches here.
        if event.button() == Qt.MouseButton.BackButton and self.is_timer_open():
            self.show_list()
            return
        super().mousePressEvent(event)

    def _on_show_done_toggled(self, show: bool) -> None:
        self._rebuild_list()
        self.show_done_changed.emit(show)

    def _schedule_midnight(self) -> None:
        now = datetime.now()
        midnight = datetime.combine(now.date() + timedelta(days=1), time())
        self._midnight.start(int((midnight - now).total_seconds() * 1000) + 1000)

    def _on_midnight(self) -> None:
        self._rebuild_list()  # "Due today" and "Overdue" move on with the date
        self._schedule_midnight()

    # The lists

    def _update_sections(self) -> None:
        has_tasks = any(s.is_google for s in self._manager.all_settings())
        show_google = self._google_enabled or has_tasks
        # The empty card only while there is no timer at all, done ones included.
        nothing_listed = not self._manager.ids() and not show_google
        self._list_page.set_sections(google_visible=show_google, empty=nothing_listed)

    def _set_current(self, item: QTreeWidgetItem | None) -> None:
        """Make `item` current in its tree and clear the other tree, without signals."""
        for tree in (self._tree, self._google_tree):
            tree.blockSignals(True)
            if item is not None and item.treeWidget() is tree:
                tree.setCurrentItem(item)
            else:
                tree.setCurrentItem(None)
                tree.clearSelection()
            tree.blockSignals(False)

    def _rebuild_list(self) -> None:
        """Recreate both trees.

        My timers: flat while no timer has a group, otherwise one header per group.
        Google Tasks: one header per Google list.
        """
        all_settings = self._manager.all_settings()
        local = [s for s in all_settings if not s.is_google and (self.shows_done() or not s.done)]
        google = [s for s in all_settings if s.is_google]

        for tree in (self._tree, self._google_tree):
            tree.blockSignals(True)
            tree.clear()
        self._items = {}
        self._headers = {}
        self._completing &= {s.google_task_id for s in google}
        self._reopening &= {t.task_id for t in self._completed}
        self._list_titles = (
            self._google_lists
            | {t.list_id: t.list_title for t in self._completed}
            | {s.google_list_id or "": s.google_list_title or "" for s in google}
        )
        if any(s.group for s in local):
            names: list[str | None] = [
                g for g in self._manager.groups() if any(s.group == g for s in local)
            ]
            if any(s.group is None for s in local):
                names.append(None)
            for name in names:
                self._headers[name] = timer_tree.make_header(name, self._tree)
        for list_id in sorted(self._list_titles, key=lambda i: self._list_titles[i].casefold()):
            key = (GOOGLE, list_id)
            self._headers[key] = timer_tree.make_header(key, self._google_tree)

        for settings in local + google:
            if settings.is_google:
                ticked = settings.google_task_id in self._completing
            else:
                ticked = settings.done
            item = timer_tree.make_timer_item(settings, ticked)
            self._add_to_tree(item, timer_tree.timer_key(settings), google=settings.is_google)
            self._items[settings.id] = item
            self._refresh_item(settings.id)
        for task in self._completed:
            unticked = task.task_id in self._reopening
            item = timer_tree.make_completed_item(task, unticked, self._google_tree.font())
            self._add_to_tree(item, (GOOGLE, task.list_id), google=True)

        for key, header in self._headers.items():
            header.setExpanded(key not in self._collapsed)
            self._refresh_header(key)

        if self._selected_id not in self._items:
            self._selected_id = next(iter(self._items), None)
            self.show_list()  # the open timer went: don't swap another one in under the user
        for tree in (self._tree, self._google_tree):
            tree.blockSignals(False)
        self._set_current(self._items.get(self._selected_id or ""))
        self._update_sections()
        self._sync_view()

    def _add_to_tree(self, item: QTreeWidgetItem, key: HeaderKey, *, google: bool) -> None:
        """Put `item` under its header, or at the top level of its tree when it has none."""
        parent = self._headers.get(key)
        if parent is not None:
            parent.addChild(item)
        else:
            (self._google_tree if google else self._tree).addTopLevelItem(item)

    def _refresh_item(self, timer_id: str) -> None:
        item = self._items.get(timer_id)
        if timer_id not in self._manager.ids():
            return
        settings = self._manager.settings(timer_id)
        hidden = settings.done and not settings.is_google and not self.shows_done()
        if (item is None) != hidden:
            self._rebuild_list()  # ticked off while done timers are hidden, or brought back
            return
        if item is None:
            return
        key = timer_tree.timer_key(settings)
        list_renamed = settings.is_google and self._list_titles.get(
            settings.google_list_id or ""
        ) != (settings.google_list_title or "")
        if timer_tree.key_of(item) != key or list_renamed:
            self._rebuild_list()  # moved to another group or list
            return
        timer_tree.render_timer_item(item, settings, self._manager.timer(timer_id))
        if timer_id == self._selected_id:
            self._view.set_name(settings.name)
            self._view.set_due(settings.due)
        if key in self._headers:
            self._refresh_header(key)

    def _refresh_header(self, key: HeaderKey) -> None:
        header = self._headers[key]
        timer_ids = timer_tree.child_timer_ids(header)
        running = any(self._manager.timer(timer_id).is_running for timer_id in timer_ids)
        label = timer_tree.header_label(key, self._list_titles)
        timer_tree.set_header_text(header, label, len(timer_ids), running)

    def _sync_view(self) -> None:
        """Point the view at the selected timer; back to the list when there is none."""
        timer_id = self._selected_id
        is_google = timer_id is not None and self._manager.settings(timer_id).is_google
        self._timer_page.set_actions(
            has_timer=timer_id is not None,
            can_duplicate=timer_id is not None and not is_google,  # one timer per task
        )
        if timer_id is None:
            self._view.set_timer(None)
            self.show_list()
            return
        settings = self._manager.settings(timer_id)
        self._view.set_timer(self._manager.timer(timer_id), settings.name)
        self._view.set_due(settings.due)
        self.selection_changed.emit(timer_id)

    # Tree events

    def _on_current_item_changed(self, current: QTreeWidgetItem | None, _previous) -> None:
        if current is None or not timer_tree.is_timer(current):
            return  # keep showing the selected timer
        self._selected_id = timer_tree.timer_id_of(current)
        self._set_current(current)  # deselect the other list
        self._sync_view()

    def _on_item_clicked(self, item: QTreeWidgetItem, _column: int) -> None:
        if timer_tree.is_header(item):
            item.setExpanded(not item.isExpanded())
        elif timer_tree.is_timer(item) and item is not self._just_changed:  # not a tick-box click
            self.open_timer(timer_tree.timer_id_of(item))

    def _forget_change(self) -> None:
        self._just_changed = None

    def _on_item_activated(self, item: QTreeWidgetItem, _column: int) -> None:
        if timer_tree.is_timer(item):
            self.open_timer(timer_tree.timer_id_of(item))

    def _on_item_changed(self, item: QTreeWidgetItem, _column: int) -> None:
        """A tick box was clicked: tick a local timer off, or complete or reopen a task."""
        if not item.flags() & Qt.ItemFlag.ItemIsUserCheckable:
            return
        # A click on the tick box sends this, then itemClicked, in the same mouse release.
        self._just_changed = item
        QTimer.singleShot(0, self._forget_change)  # once this event is over
        checked = item.checkState(0) == Qt.CheckState.Checked
        task = timer_tree.completed_task_of(item)
        if task is not None:
            if not checked and task.task_id not in self._reopening:
                self._reopening.add(task.task_id)
                self.reopen_requested.emit(task)
            return
        timer_id = timer_tree.timer_id_of(item)
        settings = self._manager.settings(timer_id)
        if not settings.is_google:
            if checked != settings.done:
                self.done_changed.emit(timer_id, checked)
            return
        task_id = settings.google_task_id or ""
        if checked and task_id not in self._completing:
            self._completing.add(task_id)
            self.complete_requested.emit(timer_id)

    def _on_group_toggled(self, header: QTreeWidgetItem, *, expanded: bool) -> None:
        key = timer_tree.key_of(header)
        if expanded:
            self._collapsed.discard(key)
        else:
            self._collapsed.add(key)
        if key in self._headers:
            self._refresh_header(key)

    def _on_context_menu(self, tree: TimerTree, pos: QPoint) -> None:
        menu = self._menus.build(tree.itemAt(pos), tree)
        menu.exec(tree.viewport().mapToGlobal(pos))
        menu.deleteLater()

    def _emit_for_selected(self, signal: SignalInstance) -> None:
        if self._selected_id is not None:
            signal.emit(self._selected_id)

    def _confirm_delete(self, settings: TimerSettings) -> bool:
        if settings.is_google:
            title = "Delete task"
            text = (
                f"Delete the task “{settings.name}” from Google Tasks? "
                "This also deletes it in Google."
            )
        else:
            title, text = "Delete timer", f'Delete the timer "{settings.name}"?'
        answer = QMessageBox.question(self, title, text)
        return answer == QMessageBox.StandardButton.Yes
