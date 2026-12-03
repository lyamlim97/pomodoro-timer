from PySide6.QtCore import QPoint, Qt, Signal, SignalInstance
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
    QStackedWidget,
    QTreeWidget,
    QTreeWidgetItem,
    QVBoxLayout,
    QWidget,
)

from pomodoro.services.timer_manager import TimerManager
from pomodoro.ui.progress_ring import format_mmss
from pomodoro.ui.theme import MUTED, PHASE_COLORS
from pomodoro.ui.timer_view import TimerView

ID_ROLE = Qt.ItemDataRole.UserRole  # on timer items
GROUP_ROLE = Qt.ItemDataRole.UserRole + 1  # on timer items and group headers
UNGROUPED_LABEL = "Ungrouped"
SIDEBAR_WIDTH = 260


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
    selection_changed = Signal(str)

    def __init__(self, manager: TimerManager, selected_id: str | None = None) -> None:
        super().__init__()
        self._manager = manager
        self._selected_id: str | None = None
        self._items: dict[str, QTreeWidgetItem] = {}
        self._headers: dict[str | None, QTreeWidgetItem] = {}
        self._collapsed: set[str | None] = set()
        self.setWindowTitle("Pomodoro")

        self._tree = QTreeWidget()
        self._tree.setObjectName("timerList")
        self._tree.setHeaderHidden(True)
        self._tree.setRootIsDecorated(False)
        self._tree.setIndentation(0)  # an indent shows as a dark strip beside the selection
        self._tree.setExpandsOnDoubleClick(False)
        self._tree.setToolTip("Double-click a timer to edit it. Right-click for more.")
        self._tree.setContextMenuPolicy(Qt.ContextMenuPolicy.CustomContextMenu)
        self._tree.customContextMenuRequested.connect(self._on_context_menu)
        self._tree.currentItemChanged.connect(self._on_current_item_changed)
        self._tree.itemClicked.connect(self._on_item_clicked)
        self._tree.itemDoubleClicked.connect(self._on_item_double_clicked)
        self._tree.itemExpanded.connect(lambda item: self._on_group_toggled(item, expanded=True))
        self._tree.itemCollapsed.connect(lambda item: self._on_group_toggled(item, expanded=False))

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

        sidebar = QVBoxLayout()
        sidebar.setSpacing(8)
        sidebar.addWidget(self._tree, stretch=1)
        sidebar.addLayout(list_buttons)
        sidebar_widget = QWidget()
        sidebar_widget.setLayout(sidebar)
        sidebar_widget.setFixedWidth(SIDEBAR_WIDTH)

        self._view = TimerView()
        self._view.settings_requested.connect(self.settings_requested)
        self._empty = self._build_empty_state()
        self._stack = QStackedWidget()
        self._stack.addWidget(self._view)
        self._stack.addWidget(self._empty)

        layout = QHBoxLayout()
        layout.setContentsMargins(20, 20, 20, 20)
        layout.setSpacing(16)
        layout.addWidget(sidebar_widget)
        layout.addWidget(self._stack, stretch=1)

        central = QWidget()
        central.setLayout(layout)
        self.setCentralWidget(central)

        manager.timers_changed.connect(self._rebuild_list)
        manager.timer_changed.connect(self._refresh_item)
        self._selected_id = selected_id
        self._rebuild_list()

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
        self._tree.blockSignals(True)
        self._tree.setCurrentItem(item)
        self._tree.blockSignals(False)
        self._sync_view()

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
        """Recreate the tree: flat while no timer has a group, otherwise one header per group."""
        all_settings = self._manager.all_settings()
        grouped = any(s.group for s in all_settings)

        self._tree.blockSignals(True)
        self._tree.clear()
        self._items = {}
        self._headers = {}
        if grouped:
            names: list[str | None] = list(self._manager.groups())
            if any(s.group is None for s in all_settings):
                names.append(None)
            for name in names:
                self._headers[name] = self._make_header(name)

        for settings in all_settings:
            item = QTreeWidgetItem()
            item.setData(0, ID_ROLE, settings.id)
            item.setData(0, GROUP_ROLE, settings.group)
            parent = self._headers.get(settings.group)
            if parent is None:
                self._tree.addTopLevelItem(item)
            else:
                parent.addChild(item)
            self._items[settings.id] = item
            self._refresh_item(settings.id)

        for name, header in self._headers.items():
            header.setExpanded(name not in self._collapsed)
            self._refresh_header(name)

        if self._selected_id not in self._items:
            self._selected_id = next(iter(self._items), None)
        if self._selected_id is not None:
            self._tree.setCurrentItem(self._items[self._selected_id])
        self._tree.blockSignals(False)
        self._sync_view()

    def _make_header(self, name: str | None) -> QTreeWidgetItem:
        header = QTreeWidgetItem()
        header.setData(0, GROUP_ROLE, name)
        header.setFlags(Qt.ItemFlag.ItemIsEnabled)  # not selectable
        font = QFont(self._tree.font())
        font.setWeight(QFont.Weight.DemiBold)
        header.setFont(0, font)
        header.setForeground(0, QColor(MUTED))
        self._tree.addTopLevelItem(header)
        return header

    def _is_header(self, item: QTreeWidgetItem) -> bool:
        return item.data(0, ID_ROLE) is None

    def _refresh_item(self, timer_id: str) -> None:
        item = self._items.get(timer_id)
        if item is None:
            return
        settings = self._manager.settings(timer_id)
        if item.data(0, GROUP_ROLE) != settings.group:
            self._rebuild_list()  # moved to another group
            return
        timer = self._manager.timer(timer_id)
        marker = "▶ " if timer.is_running else ""
        item.setText(
            0, f"{marker}{settings.name}\n{format_mmss(timer.remaining())} · {timer.phase.label}"
        )
        if timer.is_running:
            item.setForeground(0, PHASE_COLORS[timer.phase])
        else:
            item.setData(0, Qt.ItemDataRole.ForegroundRole, None)
        if timer_id == self._selected_id:
            self._view.set_name(settings.name)
        if settings.group in self._headers:
            self._refresh_header(settings.group)

    def _refresh_header(self, name: str | None) -> None:
        header = self._headers[name]
        children = [header.child(i).data(0, ID_ROLE) for i in range(header.childCount())]
        running = any(self._manager.timer(timer_id).is_running for timer_id in children)
        arrow = "▾" if header.isExpanded() else "▸"
        marker = " ▶" if running and not header.isExpanded() else ""
        header.setText(0, f"{arrow} {name or UNGROUPED_LABEL} ({len(children)}){marker}")

    def _on_current_item_changed(self, current: QTreeWidgetItem | None, _previous) -> None:
        if current is None or self._is_header(current):
            return  # keep showing the selected timer
        self._selected_id = current.data(0, ID_ROLE)
        self._sync_view()

    def _on_item_clicked(self, item: QTreeWidgetItem, _column: int) -> None:
        if self._is_header(item):
            item.setExpanded(not item.isExpanded())

    def _on_item_double_clicked(self, item: QTreeWidgetItem, _column: int) -> None:
        if not self._is_header(item):
            self.edit_requested.emit(item.data(0, ID_ROLE))

    def _on_group_toggled(self, header: QTreeWidgetItem, *, expanded: bool) -> None:
        name = header.data(0, GROUP_ROLE)
        if expanded:
            self._collapsed.discard(name)
        else:
            self._collapsed.add(name)
        if name in self._headers:
            self._refresh_header(name)

    def _sync_view(self) -> None:
        """Point the view at the selected timer, or show the empty state when there is none."""
        timer_id = self._selected_id
        for button in (self._edit_button, self._duplicate_button, self._delete_button):
            button.setEnabled(timer_id is not None)
        if timer_id is None:
            self._view.set_timer(None)
            self._stack.setCurrentWidget(self._empty)
            return
        self._view.set_timer(self._manager.timer(timer_id), self._manager.settings(timer_id).name)
        self._stack.setCurrentWidget(self._view)
        self.selection_changed.emit(timer_id)

    def _on_context_menu(self, pos: QPoint) -> None:
        menu = self._build_context_menu(self._tree.itemAt(pos))
        menu.exec(self._tree.viewport().mapToGlobal(pos))
        menu.deleteLater()

    def _build_context_menu(self, item: QTreeWidgetItem | None) -> QMenu:
        menu = QMenu(self)
        if item is None:
            menu.addAction("Add timer", self.add_requested.emit)
        elif self._is_header(item):
            self._add_group_actions(menu, item.data(0, GROUP_ROLE))
        else:
            self._add_timer_actions(menu, item.data(0, ID_ROLE))
        return menu

    def _add_group_actions(self, menu: QMenu, name: str | None) -> None:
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
        if timer_id is not None and self._confirm_delete(self._manager.settings(timer_id).name):
            self.delete_requested.emit(timer_id)

    def _confirm_delete(self, name: str) -> bool:
        answer = QMessageBox.question(self, "Delete timer", f'Delete the timer "{name}"?')
        return answer == QMessageBox.StandardButton.Yes
