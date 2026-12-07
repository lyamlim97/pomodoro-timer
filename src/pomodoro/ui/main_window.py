from collections.abc import Iterable, Sequence
from datetime import datetime, time, timedelta

from PySide6.QtCore import QPoint, Qt, QTimer, Signal, SignalInstance
from PySide6.QtGui import QColor, QFont
from PySide6.QtWidgets import (
    QFrame,
    QGridLayout,
    QHBoxLayout,
    QInputDialog,
    QLabel,
    QMainWindow,
    QMenu,
    QMessageBox,
    QPushButton,
    QSplitter,
    QStackedWidget,
    QTreeWidget,
    QTreeWidgetItem,
    QVBoxLayout,
    QWidget,
)

from pomodoro.core.google_merge import RemoteList, RemoteTask
from pomodoro.core.settings import TimerSettings
from pomodoro.services.timer_manager import TimerManager
from pomodoro.ui.progress_ring import format_mmss
from pomodoro.ui.theme import MUTED, PHASE_COLORS
from pomodoro.ui.timer_view import DUE_COLORS, TimerView, due_status, due_text

ID_ROLE = Qt.ItemDataRole.UserRole  # on timer items
GROUP_ROLE = Qt.ItemDataRole.UserRole + 1  # on timer items and group headers
GOOGLE_LIST_ROLE = Qt.ItemDataRole.UserRole + 2  # on Google timer items and list headers
COMPLETED_ROLE = Qt.ItemDataRole.UserRole + 3  # the RemoteTask, on completed task items
UNGROUPED_LABEL = "Ungrouped"
SYNC_LABEL = "⟳"
SYNCING_LABEL = "…"
SHOW_COMPLETED_LABEL = "Show completed (last 7 days)"
SHOW_DONE_LABEL = "Show done timers"
SIDEBAR_WIDTH = 260  # starting width; the user can drag it
SIDEBAR_MIN_WIDTH = 220
VIEW_MIN_WIDTH = 280

GOOGLE = "google"
# A header is a local group name, None for "Ungrouped", or (GOOGLE, list id).
HeaderKey = str | None | tuple[str, str]


def _timer_key(settings: TimerSettings) -> HeaderKey:
    return (GOOGLE, settings.google_list_id or "") if settings.is_google else settings.group


def _is_google_key(key: HeaderKey) -> bool:
    return isinstance(key, tuple)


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
        self.setWindowTitle("Pomodoro")

        self._tree = self._make_tree()
        self._google_tree = self._make_tree()

        add_button = QPushButton("+ Add")
        self._edit_button = QPushButton("Edit")
        self._duplicate_button = QPushButton("Duplicate")
        self._delete_button = QPushButton("Delete")
        add_button.clicked.connect(self.add_requested)
        self._edit_button.clicked.connect(lambda: self._emit_for_selected(self.edit_requested))
        self._duplicate_button.clicked.connect(
            lambda: self._emit_for_selected(self.duplicate_requested)
        )
        self._delete_button.clicked.connect(self._on_delete_clicked)

        list_buttons = QGridLayout()
        list_buttons.setSpacing(6)
        for index, button in enumerate(
            (add_button, self._edit_button, self._duplicate_button, self._delete_button)
        ):
            button.setObjectName("sidebarButton")
            button.setCursor(Qt.CursorShape.PointingHandCursor)
            list_buttons.addWidget(button, index // 2, index % 2)

        self._sync_button = QPushButton(SYNC_LABEL)
        self._sync_button.setObjectName("sectionButton")
        self._sync_button.setToolTip("Sync with Google Tasks now")
        self._sync_button.setAccessibleName("Sync with Google Tasks now")
        self._sync_button.setCursor(Qt.CursorShape.PointingHandCursor)
        self._sync_button.clicked.connect(self.refresh_requested)
        self._new_task_button = QPushButton("＋")
        self._new_task_button.setObjectName("sectionButton")
        self._new_task_button.setToolTip("New Google task")
        self._new_task_button.setAccessibleName("New Google task")
        self._new_task_button.setCursor(Qt.CursorShape.PointingHandCursor)
        self._new_task_button.clicked.connect(lambda: self.new_task_requested.emit(""))
        self._show_done_button = QPushButton("✓")
        self._show_done_button.setObjectName("sectionButton")
        self._show_done_button.setCheckable(True)
        self._show_done_button.setChecked(show_done)
        self._show_done_button.setToolTip(SHOW_DONE_LABEL)
        self._show_done_button.setAccessibleName(SHOW_DONE_LABEL)
        self._show_done_button.setCursor(Qt.CursorShape.PointingHandCursor)
        self._show_done_button.toggled.connect(self._on_show_done_toggled)
        self._show_completed_button = QPushButton("✓")
        self._show_completed_button.setObjectName("sectionButton")
        self._show_completed_button.setCheckable(True)
        self._show_completed_button.setToolTip(SHOW_COMPLETED_LABEL)
        self._show_completed_button.setAccessibleName(SHOW_COMPLETED_LABEL)
        self._show_completed_button.setCursor(Qt.CursorShape.PointingHandCursor)
        self._show_completed_button.toggled.connect(self.show_completed_changed)

        self._google_panel = self._make_panel(
            "Google Tasks",
            self._google_tree,
            (self._new_task_button, self._show_completed_button, self._sync_button),
        )
        self._splitter = QSplitter(Qt.Orientation.Vertical)
        self._splitter.setChildrenCollapsible(False)
        self._splitter.addWidget(
            self._make_panel("My timers", self._tree, (self._show_done_button,))
        )
        self._splitter.addWidget(self._google_panel)

        sidebar = QVBoxLayout()
        sidebar.setSpacing(8)
        sidebar.addWidget(self._splitter, stretch=1)
        sidebar.addLayout(list_buttons)
        sidebar_widget = QWidget()
        sidebar_widget.setLayout(sidebar)
        sidebar_widget.setMinimumWidth(SIDEBAR_MIN_WIDTH)

        self._view = TimerView()
        self._view.settings_requested.connect(self.settings_requested)
        self._empty = self._build_empty_state()
        self._stack = QStackedWidget()
        self._stack.addWidget(self._view)
        self._stack.addWidget(self._empty)
        self._stack.setMinimumWidth(VIEW_MIN_WIDTH)

        # Drag the handle to resize the sidebar; a wider window widens the timer view.
        self._main_splitter = QSplitter(Qt.Orientation.Horizontal)
        self._main_splitter.setChildrenCollapsible(False)
        self._main_splitter.addWidget(sidebar_widget)
        self._main_splitter.addWidget(self._stack)
        self._main_splitter.setStretchFactor(0, 0)
        self._main_splitter.setStretchFactor(1, 1)
        self._main_splitter.setSizes([SIDEBAR_WIDTH, VIEW_MIN_WIDTH])

        layout = QHBoxLayout()
        layout.setContentsMargins(20, 20, 20, 20)
        layout.addWidget(self._main_splitter)

        central = QWidget()
        central.setLayout(layout)
        self.setCentralWidget(central)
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

    @property
    def view(self) -> TimerView:
        return self._view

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

    def set_google_enabled(self, enabled: bool) -> None:
        """Whether the user is signed in to Google; the Google Tasks panel shows while they are."""
        self._google_enabled = enabled
        self._update_google_panel()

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
        return self._show_done_button.isChecked()

    def _on_show_done_toggled(self, show: bool) -> None:
        self._rebuild_list()
        self.show_done_changed.emit(show)

    def set_show_completed(self, show: bool) -> None:
        self._show_completed_button.blockSignals(True)
        self._show_completed_button.setChecked(show)
        self._show_completed_button.blockSignals(False)

    def reset_task_ticks(self) -> None:
        """Put every tick box back as Google has it, e.g. after Google refused a change."""
        if self._completing or self._reopening:
            self._completing.clear()
            self._reopening.clear()
            self._rebuild_list()

    def set_syncing(self, syncing: bool) -> None:
        self._sync_button.setText(SYNCING_LABEL if syncing else SYNC_LABEL)
        self._sync_button.setEnabled(not syncing)

    def show_status(self, message: str, timeout_ms: int = 10_000) -> None:
        self.statusBar().showMessage(message, timeout_ms)

    def _make_tree(self) -> QTreeWidget:
        tree = QTreeWidget()
        tree.setObjectName("timerList")
        tree.setHeaderHidden(True)
        tree.setRootIsDecorated(False)
        tree.setIndentation(0)  # an indent shows as a dark strip beside the selection
        tree.setExpandsOnDoubleClick(False)
        tree.setToolTip("Double-click a timer to edit it. Right-click for more.")
        tree.setContextMenuPolicy(Qt.ContextMenuPolicy.CustomContextMenu)
        tree.customContextMenuRequested.connect(lambda pos: self._on_context_menu(tree, pos))
        tree.currentItemChanged.connect(self._on_current_item_changed)
        tree.itemClicked.connect(self._on_item_clicked)
        tree.itemDoubleClicked.connect(self._on_item_double_clicked)
        tree.itemExpanded.connect(lambda item: self._on_group_toggled(item, expanded=True))
        tree.itemCollapsed.connect(lambda item: self._on_group_toggled(item, expanded=False))
        tree.itemChanged.connect(self._on_item_changed)
        return tree

    @staticmethod
    def _make_panel(title: str, tree: QTreeWidget, buttons: Sequence[QPushButton] = ()) -> QWidget:
        label = QLabel(title.upper())
        label.setObjectName("sectionLabel")
        header = QHBoxLayout()
        header.setContentsMargins(4, 0, 0, 0)
        header.setSpacing(4)
        header.addWidget(label, stretch=1)
        for button in buttons:
            header.addWidget(button)
        panel = QWidget()
        layout = QVBoxLayout(panel)
        layout.setContentsMargins(0, 0, 0, 0)
        layout.setSpacing(4)
        layout.addLayout(header)
        layout.addWidget(tree, stretch=1)
        return panel

    def _schedule_midnight(self) -> None:
        now = datetime.now()
        midnight = datetime.combine(now.date() + timedelta(days=1), time())
        self._midnight.start(int((midnight - now).total_seconds() * 1000) + 1000)

    def _on_midnight(self) -> None:
        self._rebuild_list()  # "Due today" and "Overdue" move on with the date
        self._schedule_midnight()

    def _update_google_panel(self) -> None:
        has_tasks = any(s.is_google for s in self._manager.all_settings())
        self._google_panel.setVisible(self._google_enabled or has_tasks)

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

    def _build_empty_state(self) -> QWidget:
        message = QLabel("No timers yet", alignment=Qt.AlignmentFlag.AlignCenter)
        message.setObjectName("emptyLabel")
        card = QFrame()
        card.setObjectName("card")
        card_layout = QVBoxLayout(card)
        card_layout.addWidget(message)

        add_button = QPushButton("+ Add timer")
        add_button.clicked.connect(self.add_requested)
        settings_button = QPushButton("⚙")
        settings_button.setObjectName("iconButton")
        settings_button.setToolTip("Settings (all timers)")
        settings_button.setAccessibleName("Settings")
        settings_button.clicked.connect(self.settings_requested)
        buttons = QHBoxLayout()
        buttons.setSpacing(8)
        buttons.addWidget(add_button, stretch=1)
        buttons.addWidget(settings_button)
        for button in (add_button, settings_button):
            button.setCursor(Qt.CursorShape.PointingHandCursor)

        widget = QWidget()
        layout = QVBoxLayout(widget)
        layout.setContentsMargins(0, 0, 0, 0)
        layout.setSpacing(16)
        layout.addWidget(card, stretch=1)
        layout.addLayout(buttons)
        self._empty_add_button = add_button
        return widget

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
        self._list_titles = dict(self._google_lists)
        self._completing &= {s.google_task_id for s in google}
        self._reopening &= {t.task_id for t in self._completed}
        self._list_titles.update({t.list_id: t.list_title for t in self._completed})
        self._list_titles.update(
            {s.google_list_id or "": s.google_list_title or "" for s in google}
        )
        if any(s.group for s in local):
            names: list[str | None] = [
                g for g in self._manager.groups() if any(s.group == g for s in local)
            ]
            if any(s.group is None for s in local):
                names.append(None)
            for name in names:
                self._headers[name] = self._make_header(name, self._tree)
        for list_id in sorted(self._list_titles, key=lambda i: self._list_titles[i].casefold()):
            key = (GOOGLE, list_id)
            self._headers[key] = self._make_header(key, self._google_tree)

        for settings in local + google:
            item = QTreeWidgetItem()
            item.setData(0, ID_ROLE, settings.id)
            self._set_key(item, _timer_key(settings))
            parent = self._headers.get(_timer_key(settings))
            if parent is not None:
                parent.addChild(item)
            elif settings.is_google:
                self._google_tree.addTopLevelItem(item)
            else:
                self._tree.addTopLevelItem(item)
            self._items[settings.id] = item
            item.setFlags(item.flags() | Qt.ItemFlag.ItemIsUserCheckable)
            if settings.is_google:
                ticked = settings.google_task_id in self._completing
                item.setToolTip(0, "Tick to mark it complete in Google Tasks.")
            else:
                ticked = settings.done
                item.setToolTip(0, "Tick to mark it done. Untick to bring it back.")
            item.setCheckState(0, Qt.CheckState.Checked if ticked else Qt.CheckState.Unchecked)
            self._refresh_item(settings.id)
        for task in self._completed:
            self._add_completed_item(task)

        for key, header in self._headers.items():
            header.setExpanded(key not in self._collapsed)
            self._refresh_header(key)

        if self._selected_id not in self._items:
            self._selected_id = next(iter(self._items), None)
        for tree in (self._tree, self._google_tree):
            tree.blockSignals(False)
        self._set_current(self._items.get(self._selected_id or ""))
        self._update_google_panel()
        self._sync_view()

    def _add_completed_item(self, task: RemoteTask) -> None:
        item = QTreeWidgetItem([task.title])
        item.setData(0, COMPLETED_ROLE, task)
        # Not selectable: it has no timer.
        item.setFlags(Qt.ItemFlag.ItemIsEnabled | Qt.ItemFlag.ItemIsUserCheckable)
        unticked = task.task_id in self._reopening
        item.setCheckState(0, Qt.CheckState.Unchecked if unticked else Qt.CheckState.Checked)
        item.setForeground(0, QColor(MUTED))
        item.setToolTip(0, "Completed. Untick to mark it not complete.")
        font = QFont(self._google_tree.font())
        font.setStrikeOut(True)
        item.setFont(0, font)
        parent = self._headers.get((GOOGLE, task.list_id))
        if parent is not None:
            parent.addChild(item)
        else:
            self._google_tree.addTopLevelItem(item)

    def _make_header(self, key: HeaderKey, tree: QTreeWidget) -> QTreeWidgetItem:
        header = QTreeWidgetItem()
        self._set_key(header, key)
        header.setFlags(Qt.ItemFlag.ItemIsEnabled)  # not selectable
        font = QFont(tree.font())
        font.setWeight(QFont.Weight.DemiBold)
        header.setFont(0, font)
        header.setForeground(0, QColor(MUTED))
        tree.addTopLevelItem(header)
        return header

    @staticmethod
    def _set_key(item: QTreeWidgetItem, key: HeaderKey) -> None:
        if _is_google_key(key):
            item.setData(0, GOOGLE_LIST_ROLE, key[1])
        else:
            item.setData(0, GROUP_ROLE, key)

    @staticmethod
    def _key(item: QTreeWidgetItem) -> HeaderKey:
        list_id = item.data(0, GOOGLE_LIST_ROLE)
        return (GOOGLE, list_id) if list_id is not None else item.data(0, GROUP_ROLE)

    @staticmethod
    def _is_header(item: QTreeWidgetItem) -> bool:
        return item.data(0, ID_ROLE) is None and item.data(0, COMPLETED_ROLE) is None

    @staticmethod
    def _is_timer(item: QTreeWidgetItem) -> bool:
        return item.data(0, ID_ROLE) is not None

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
        key = _timer_key(settings)
        list_renamed = settings.is_google and self._list_titles.get(
            settings.google_list_id or ""
        ) != (settings.google_list_title or "")
        if self._key(item) != key or list_renamed:
            self._rebuild_list()  # moved to another group or list
            return
        timer = self._manager.timer(timer_id)
        marker = "▶ " if timer.is_running else ""
        due = f" · {due_text(settings.due)}" if settings.due else ""
        item.setText(
            0,
            f"{marker}{settings.name}\n{format_mmss(timer.remaining())} · {timer.phase.label}{due}",
        )
        due_color = DUE_COLORS.get(due_status(settings.due))
        if not settings.is_google:
            done_state = Qt.CheckState.Checked if settings.done else Qt.CheckState.Unchecked
            if item.checkState(0) != done_state:
                item.setCheckState(0, done_state)
            font = QFont(self._tree.font())
            font.setStrikeOut(settings.done)
            item.setFont(0, font)
        if timer.is_running:
            item.setForeground(0, PHASE_COLORS[timer.phase])
        elif settings.done:
            item.setForeground(0, QColor(MUTED))
        elif due_color is not None:
            item.setForeground(0, QColor(due_color))
        else:
            item.setData(0, Qt.ItemDataRole.ForegroundRole, None)
        if timer_id == self._selected_id:
            self._view.set_name(settings.name)
            self._view.set_due(settings.due)
        if key in self._headers:
            self._refresh_header(key)

    def _header_label(self, key: HeaderKey) -> str:
        if _is_google_key(key):
            return self._list_titles.get(key[1]) or "Untitled list"
        return key or UNGROUPED_LABEL

    def _refresh_header(self, key: HeaderKey) -> None:
        header = self._headers[key]
        children = [
            child.data(0, ID_ROLE)
            for child in (header.child(i) for i in range(header.childCount()))
            if self._is_timer(child)
        ]
        running = any(self._manager.timer(timer_id).is_running for timer_id in children)
        arrow = "▾" if header.isExpanded() else "▸"
        marker = " ▶" if running and not header.isExpanded() else ""
        header.setText(0, f"{arrow} {self._header_label(key)} ({len(children)}){marker}")

    def _on_current_item_changed(self, current: QTreeWidgetItem | None, _previous) -> None:
        if current is None or not self._is_timer(current):
            return  # keep showing the selected timer
        self._selected_id = current.data(0, ID_ROLE)
        self._set_current(current)  # deselect the other list
        self._sync_view()

    def _on_item_clicked(self, item: QTreeWidgetItem, _column: int) -> None:
        if self._is_header(item):
            item.setExpanded(not item.isExpanded())

    def _on_item_changed(self, item: QTreeWidgetItem, _column: int) -> None:
        """A Google task's tick box was clicked: complete it, or reopen a completed one."""
        if not item.flags() & Qt.ItemFlag.ItemIsUserCheckable:
            return
        checked = item.checkState(0) == Qt.CheckState.Checked
        task = item.data(0, COMPLETED_ROLE)
        if task is not None:
            if not checked and task.task_id not in self._reopening:
                self._reopening.add(task.task_id)
                self.reopen_requested.emit(task)
            return
        timer_id = item.data(0, ID_ROLE)
        settings = self._manager.settings(timer_id)
        if not settings.is_google:
            if checked != settings.done:
                self.done_changed.emit(timer_id, checked)
            return
        task_id = settings.google_task_id or ""
        if checked and task_id not in self._completing:
            self._completing.add(task_id)
            self.complete_requested.emit(timer_id)

    def _on_item_double_clicked(self, item: QTreeWidgetItem, _column: int) -> None:
        if self._is_timer(item):
            self.edit_requested.emit(item.data(0, ID_ROLE))

    def _on_group_toggled(self, header: QTreeWidgetItem, *, expanded: bool) -> None:
        key = self._key(header)
        if expanded:
            self._collapsed.discard(key)
        else:
            self._collapsed.add(key)
        if key in self._headers:
            self._refresh_header(key)

    def _sync_view(self) -> None:
        """Point the view at the selected timer, or show the empty state when there is none."""
        timer_id = self._selected_id
        is_google = timer_id is not None and self._manager.settings(timer_id).is_google
        self._edit_button.setEnabled(timer_id is not None)
        self._delete_button.setEnabled(timer_id is not None)
        self._duplicate_button.setEnabled(timer_id is not None and not is_google)  # one per task
        if timer_id is None:
            self._view.set_timer(None)
            self._stack.setCurrentWidget(self._empty)
            return
        settings = self._manager.settings(timer_id)
        self._view.set_timer(self._manager.timer(timer_id), settings.name)
        self._view.set_due(settings.due)
        self._stack.setCurrentWidget(self._view)
        self.selection_changed.emit(timer_id)

    def _on_context_menu(self, tree: QTreeWidget, pos: QPoint) -> None:
        menu = self._build_context_menu(tree.itemAt(pos), tree)
        menu.exec(tree.viewport().mapToGlobal(pos))
        menu.deleteLater()

    def _build_context_menu(
        self, item: QTreeWidgetItem | None, tree: QTreeWidget | None = None
    ) -> QMenu:
        menu = QMenu(self)
        if item is None and tree is self._google_tree:
            menu.addAction("New task…", lambda: self.new_task_requested.emit(""))
            self._add_google_view_actions(menu)
        elif item is None:
            menu.addAction("Add timer", self.add_requested.emit)
            menu.addSeparator()
            show = menu.addAction(SHOW_DONE_LABEL, lambda *_: self._show_done_button.toggle())
            show.setCheckable(True)
            show.setChecked(self.shows_done())
        elif item.data(0, COMPLETED_ROLE) is not None:
            task = item.data(0, COMPLETED_ROLE)
            menu.addAction("Mark not complete", lambda: self.reopen_requested.emit(task))
            self._add_google_view_actions(menu)
        elif self._is_header(item):
            self._add_group_actions(menu, self._key(item))
        elif self._manager.settings(item.data(0, ID_ROLE)).is_google:
            self._add_google_timer_actions(menu, item.data(0, ID_ROLE))
        else:
            self._add_timer_actions(menu, item.data(0, ID_ROLE))
        return menu

    def _add_google_timer_actions(self, menu: QMenu, timer_id: str) -> None:
        self.select(timer_id)
        menu.addAction("Edit…", lambda: self.edit_requested.emit(timer_id))
        menu.addAction("Mark complete", lambda: self.complete_requested.emit(timer_id))
        menu.addSeparator()
        menu.addAction("Delete…", self._on_delete_clicked)

    def _add_google_view_actions(self, menu: QMenu) -> None:
        menu.addSeparator()
        show = menu.addAction(SHOW_COMPLETED_LABEL, lambda *_: self._show_completed_button.toggle())
        show.setCheckable(True)
        show.setChecked(self._show_completed_button.isChecked())
        menu.addAction("Refresh Google Tasks", self.refresh_requested.emit)

    def _add_group_actions(self, menu: QMenu, name: HeaderKey) -> None:
        if _is_google_key(name):
            list_id = name[1]
            menu.addAction("New task in this list…", lambda: self.new_task_requested.emit(list_id))
            self._add_google_view_actions(menu)
            return
        if name is None:  # the "Ungrouped" header
            menu.addAction("Add timer here", self.add_requested.emit)
            return
        menu.addAction("Add timer to this group", lambda: self.add_to_group_requested.emit(name))
        menu.addAction("Rename group…", lambda: self._rename_group(name))
        menu.addAction("Ungroup", lambda: self.ungroup_requested.emit(name))

    def _add_timer_actions(self, menu: QMenu, timer_id: str) -> None:
        self.select(timer_id)
        current = self._manager.settings(timer_id).group
        menu.addAction("Edit…", lambda: self.edit_requested.emit(timer_id))
        menu.addAction("Duplicate", lambda: self.duplicate_requested.emit(timer_id))

        move = menu.addMenu("Move to group")
        for group in self._manager.groups():
            action = move.addAction(
                group, lambda *_, g=group: self.move_to_group_requested.emit(timer_id, g)
            )
            action.setCheckable(True)
            action.setChecked(group == current)
        if self._manager.groups():
            move.addSeparator()
        move.addAction("New group…", lambda: self._move_to_new_group(timer_id))
        remove = move.addAction(
            "Remove from group", lambda: self.move_to_group_requested.emit(timer_id, "")
        )
        remove.setEnabled(current is not None)

        menu.addSeparator()
        menu.addAction("Delete…", self._on_delete_clicked)

    def _move_to_new_group(self, timer_id: str) -> None:
        name = self._ask_group_name("New group", "")
        if name:
            self.move_to_group_requested.emit(timer_id, name)

    def _rename_group(self, old: str) -> None:
        name = self._ask_group_name("Rename group", old)
        if name and name != old:
            self.rename_group_requested.emit(old, name)

    def _ask_group_name(self, title: str, initial: str) -> str | None:
        text, ok = QInputDialog.getText(self, title, "Group name:", text=initial)
        return text.strip() if ok and text.strip() else None

    def _emit_for_selected(self, signal: SignalInstance) -> None:
        if self._selected_id is not None:
            signal.emit(self._selected_id)

    def _on_delete_clicked(self) -> None:
        timer_id = self._selected_id
        if timer_id is not None and self._confirm_delete(self._manager.settings(timer_id)):
            self.delete_requested.emit(timer_id)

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
