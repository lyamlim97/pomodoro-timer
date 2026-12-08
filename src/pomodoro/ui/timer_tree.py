"""The tree widgets listing timers, and the items in them.

Items are timers, Google tasks completed recently, or headers: a local group, "Ungrouped",
or a Google list. Each item's data roles say which.
"""

from PySide6.QtCore import Qt
from PySide6.QtGui import QColor, QFont
from PySide6.QtWidgets import QTreeWidget, QTreeWidgetItem

from pomodoro.core.google_merge import RemoteTask
from pomodoro.core.settings import TimerSettings
from pomodoro.services.timer_service import TimerService
from pomodoro.ui.formatting import DUE_COLORS, due_status, due_text, format_mmss
from pomodoro.ui.theme import MUTED, PHASE_COLORS
from pomodoro.ui.widgets import UNTITLED_LIST

ID_ROLE = Qt.ItemDataRole.UserRole  # on timer items
GROUP_ROLE = Qt.ItemDataRole.UserRole + 1  # on timer items and group headers
GOOGLE_LIST_ROLE = Qt.ItemDataRole.UserRole + 2  # on Google timer items and list headers
COMPLETED_ROLE = Qt.ItemDataRole.UserRole + 3  # the RemoteTask, on completed task items
UNGROUPED_LABEL = "Ungrouped"

GOOGLE = "google"
# A header is a local group name, None for "Ungrouped", or (GOOGLE, list id).
type HeaderKey = str | None | tuple[str, str]


class TimerTree(QTreeWidget):
    """A flat-looking tree: headers are plain rows that fold their timers away."""

    def __init__(self) -> None:
        super().__init__()
        self.setObjectName("timerList")
        self.setHeaderHidden(True)
        self.setRootIsDecorated(False)
        self.setIndentation(0)  # an indent shows as a dark strip beside the selection
        self.setExpandsOnDoubleClick(False)
        self.setToolTip("Click a timer to open it. Right-click for more.")
        self.setContextMenuPolicy(Qt.ContextMenuPolicy.CustomContextMenu)


def timer_key(settings: TimerSettings) -> HeaderKey:
    """The header a timer is listed under."""
    return (GOOGLE, settings.google_list_id or "") if settings.is_google else settings.group


def set_key(item: QTreeWidgetItem, key: HeaderKey) -> None:
    if isinstance(key, tuple):
        item.setData(0, GOOGLE_LIST_ROLE, key[1])
    else:
        item.setData(0, GROUP_ROLE, key)


def key_of(item: QTreeWidgetItem) -> HeaderKey:
    list_id = item.data(0, GOOGLE_LIST_ROLE)
    return (GOOGLE, list_id) if list_id is not None else item.data(0, GROUP_ROLE)


def timer_id_of(item: QTreeWidgetItem) -> str | None:
    return item.data(0, ID_ROLE)


def completed_task_of(item: QTreeWidgetItem) -> RemoteTask | None:
    return item.data(0, COMPLETED_ROLE)


def is_timer(item: QTreeWidgetItem) -> bool:
    return timer_id_of(item) is not None


def is_header(item: QTreeWidgetItem) -> bool:
    return not is_timer(item) and completed_task_of(item) is None


def header_label(key: HeaderKey, list_titles: dict[str, str]) -> str:
    if isinstance(key, tuple):
        return list_titles.get(key[1]) or UNTITLED_LIST
    return key or UNGROUPED_LABEL


def child_timer_ids(header: QTreeWidgetItem) -> list[str]:
    children = (header.child(i) for i in range(header.childCount()))
    return [timer_id_of(child) for child in children if is_timer(child)]


def make_header(key: HeaderKey, tree: QTreeWidget) -> QTreeWidgetItem:
    header = QTreeWidgetItem()
    set_key(header, key)
    header.setFlags(Qt.ItemFlag.ItemIsEnabled)  # not selectable
    font = QFont(tree.font())
    font.setWeight(QFont.Weight.DemiBold)
    header.setFont(0, font)
    header.setForeground(0, QColor(MUTED))
    tree.addTopLevelItem(header)
    return header


def set_header_text(header: QTreeWidgetItem, label: str, count: int, running: bool) -> None:
    arrow = "▾" if header.isExpanded() else "▸"
    marker = " ▶" if running and not header.isExpanded() else ""
    header.setText(0, f"{arrow} {label} ({count}){marker}")


def make_timer_item(settings: TimerSettings, ticked: bool) -> QTreeWidgetItem:
    """An item for a timer; `ticked` is its tick box (done, or being completed in Google)."""
    item = QTreeWidgetItem()
    item.setData(0, ID_ROLE, settings.id)
    set_key(item, timer_key(settings))
    item.setFlags(item.flags() | Qt.ItemFlag.ItemIsUserCheckable)
    if settings.is_google:
        item.setToolTip(0, "Tick to mark it complete in Google Tasks.")
    else:
        item.setToolTip(0, "Tick to mark it done. Untick to bring it back.")
    item.setCheckState(0, Qt.CheckState.Checked if ticked else Qt.CheckState.Unchecked)
    return item


def render_timer_item(item: QTreeWidgetItem, settings: TimerSettings, timer: TimerService) -> None:
    """Show the timer's name, countdown, phase and due date, coloured by its state."""
    marker = "▶ " if timer.is_running else ""
    due = f" · {due_text(settings.due)}" if settings.due else ""
    item.setText(
        0,
        f"{marker}{settings.name}\n{format_mmss(timer.remaining())} · {timer.phase.label}{due}",
    )
    if not settings.is_google:
        done_state = Qt.CheckState.Checked if settings.done else Qt.CheckState.Unchecked
        if item.checkState(0) != done_state:
            item.setCheckState(0, done_state)
        font = QFont(item.treeWidget().font())
        font.setStrikeOut(settings.done)
        item.setFont(0, font)
    due_color = DUE_COLORS.get(due_status(settings.due))
    if timer.is_running:
        item.setForeground(0, PHASE_COLORS[timer.phase])
    elif settings.done:
        item.setForeground(0, QColor(MUTED))
    elif due_color is not None:
        item.setForeground(0, QColor(due_color))
    else:
        item.setData(0, Qt.ItemDataRole.ForegroundRole, None)


def make_completed_item(task: RemoteTask, unticked: bool, font: QFont) -> QTreeWidgetItem:
    """A recently completed Google task, struck through; unticking it reopens the task."""
    item = QTreeWidgetItem([task.title])
    item.setData(0, COMPLETED_ROLE, task)
    # Not selectable: it has no timer.
    item.setFlags(Qt.ItemFlag.ItemIsEnabled | Qt.ItemFlag.ItemIsUserCheckable)
    item.setCheckState(0, Qt.CheckState.Unchecked if unticked else Qt.CheckState.Checked)
    item.setForeground(0, QColor(MUTED))
    item.setToolTip(0, "Completed. Untick to mark it not complete.")
    struck = QFont(font)
    struck.setStrikeOut(True)
    item.setFont(0, struck)
    return item
