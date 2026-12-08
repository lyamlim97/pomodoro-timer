from collections.abc import Sequence

from PySide6.QtCore import QSize, Qt
from PySide6.QtWidgets import (
    QFrame,
    QHBoxLayout,
    QLabel,
    QPushButton,
    QSplitter,
    QStackedWidget,
    QVBoxLayout,
    QWidget,
)

from pomodoro.ui.theme import ICON_GRID, app_icon
from pomodoro.ui.timer_tree import TimerTree
from pomodoro.ui.timer_view import TimerView
from pomodoro.ui.widgets import button, settings_button

SYNC_LABEL = "⟳"
SYNCING_LABEL = "…"
SHOW_COMPLETED_LABEL = "Show completed (last 7 days)"
SHOW_DONE_LABEL = "Show done timers"
APP_ICON_SIZE = 32  # a multiple of the icon's 16px grid, so its pixels stay square
PAGE_MARGIN = 20  # around each page's content
HEADER_INSET = 10  # the app header's distance from the window's top-left corner


def _section_button(text: str, tooltip: str, *, checkable: bool = False) -> QPushButton:
    return button(
        text,
        object_name="sectionButton",
        tooltip=tooltip,
        accessible_name=tooltip,
        checkable=checkable,
    )


class ListPage(QWidget):
    """The app header, "My timers" and "Google Tasks" (or an empty card), then Add and ⚙."""

    def __init__(self, parent: QWidget | None = None) -> None:
        super().__init__(parent)
        self.tree = TimerTree()
        self.google_tree = TimerTree()

        self.sync_button = _section_button(SYNC_LABEL, "Sync with Google Tasks now")
        self.new_task_button = _section_button("＋", "New Google task")
        self.show_done_button = _section_button("✓", SHOW_DONE_LABEL, checkable=True)
        self.show_completed_button = _section_button("✓", SHOW_COMPLETED_LABEL, checkable=True)

        self.google_panel = _panel(
            "Google Tasks",
            self.google_tree,
            (self.new_task_button, self.show_completed_button, self.sync_button),
        )
        self.splitter = QSplitter(Qt.Orientation.Vertical)
        self.splitter.setChildrenCollapsible(False)
        self.splitter.addWidget(_panel("My timers", self.tree, (self.show_done_button,)))
        self.splitter.addWidget(self.google_panel)

        self.empty = _empty_card()
        self.list_stack = QStackedWidget()
        self.list_stack.addWidget(self.splitter)
        self.list_stack.addWidget(self.empty)

        self.add_button = button("+ Add timer")
        self.settings_button = settings_button()
        buttons = QHBoxLayout()
        buttons.setSpacing(8)
        buttons.addWidget(self.add_button, stretch=1)
        buttons.addWidget(self.settings_button)

        body = QVBoxLayout()
        body.setContentsMargins(PAGE_MARGIN, 0, PAGE_MARGIN, PAGE_MARGIN)
        body.setSpacing(16)
        body.addWidget(self.list_stack, stretch=1)
        body.addLayout(buttons)

        layout = QVBoxLayout(self)
        layout.setContentsMargins(0, 0, 0, 0)
        layout.setSpacing(12)
        layout.addLayout(self._app_header())
        layout.addLayout(body, stretch=1)

    def set_sections(self, *, google_visible: bool, empty: bool) -> None:
        """Show the Google Tasks panel or not; the empty card replaces both lists if `empty`."""
        self.google_panel.setVisible(google_visible)
        self.list_stack.setCurrentWidget(self.empty if empty else self.splitter)

    def set_syncing(self, syncing: bool) -> None:
        self.sync_button.setText(SYNCING_LABEL if syncing else SYNC_LABEL)
        self.sync_button.setEnabled(not syncing)

    def _app_header(self) -> QHBoxLayout:
        """The app's icon and name."""
        icon = QLabel()
        icon.setObjectName("appIcon")
        # A whole multiple of the 16px art grid in physical pixels, whatever the display
        # scaling, so each art pixel is a square block of screen pixels.
        ratio = self.devicePixelRatioF()
        physical = max(ICON_GRID, int(APP_ICON_SIZE * ratio) // ICON_GRID * ICON_GRID)
        pixmap = app_icon().pixmap(QSize(physical, physical), 1.0)
        pixmap.setDevicePixelRatio(ratio)
        icon.setPixmap(pixmap)
        self.app_title = QLabel("Pomodoro")
        self.app_title.setObjectName("appTitle")
        header = QHBoxLayout()
        header.setContentsMargins(HEADER_INSET, HEADER_INSET, PAGE_MARGIN, 0)
        header.setSpacing(8)
        header.addWidget(icon)
        header.addWidget(self.app_title)
        header.addStretch(1)
        return header


def _panel(title: str, tree: TimerTree, buttons: Sequence[QPushButton]) -> QWidget:
    """A section: its title and buttons above its tree."""
    label = QLabel(title.upper())
    label.setObjectName("sectionLabel")
    header = QHBoxLayout()
    header.setContentsMargins(4, 0, 0, 0)
    header.setSpacing(4)
    header.addWidget(label, stretch=1)
    for widget in buttons:
        header.addWidget(widget)
    panel = QWidget()
    layout = QVBoxLayout(panel)
    layout.setContentsMargins(0, 0, 0, 0)
    layout.setSpacing(4)
    layout.addLayout(header)
    layout.addWidget(tree, stretch=1)
    return panel


def _empty_card() -> QWidget:
    message = QLabel("No timers yet", alignment=Qt.AlignmentFlag.AlignCenter)
    message.setObjectName("emptyLabel")
    card = QFrame()
    card.setObjectName("card")
    QVBoxLayout(card).addWidget(message)
    return card


class TimerPage(QWidget):
    """One timer's screen: Back and the timer's actions above the timer itself."""

    def __init__(self, parent: QWidget | None = None) -> None:
        super().__init__(parent)
        self.view = TimerView()
        self.back_button = button(
            "← Back", object_name="compactButton", tooltip="Back to the list (Esc)"
        )
        self.edit_button = button("Edit", object_name="compactButton")
        self.duplicate_button = button("Duplicate", object_name="compactButton")
        self.delete_button = button("Delete", object_name="compactButton")

        header = QHBoxLayout()
        header.setSpacing(6)
        header.addWidget(self.back_button)
        header.addStretch(1)
        for widget in (self.edit_button, self.duplicate_button, self.delete_button):
            header.addWidget(widget)

        layout = QVBoxLayout(self)
        layout.setContentsMargins(PAGE_MARGIN, PAGE_MARGIN, PAGE_MARGIN, PAGE_MARGIN)
        layout.setSpacing(12)
        layout.addLayout(header)
        layout.addWidget(self.view, stretch=1)

    def set_actions(self, *, has_timer: bool, can_duplicate: bool) -> None:
        self.edit_button.setEnabled(has_timer)
        self.delete_button.setEnabled(has_timer)
        self.duplicate_button.setEnabled(can_duplicate)
