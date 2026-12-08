from collections.abc import Sequence
from dataclasses import replace

from PySide6.QtCore import Signal
from PySide6.QtWidgets import (
    QCheckBox,
    QComboBox,
    QDialog,
    QDialogButtonBox,
    QFormLayout,
    QHBoxLayout,
    QLineEdit,
    QPushButton,
    QVBoxLayout,
    QWidget,
)

from pomodoro.core.google_merge import RemoteList
from pomodoro.core.settings import ALARM_SOUNDS, MINUTES_RANGE, SESSIONS_RANGE, TimerSettings
from pomodoro.ui.due_date_edit import DueDateEdit
from pomodoro.ui.widgets import dialog_buttons, list_combo, spin_box


class TimerSettingsDialog(QDialog):
    """Edits the settings of one timer."""

    preview_requested = Signal(str)  # alarm name

    def __init__(
        self,
        timer: TimerSettings,
        groups: Sequence[str] = (),
        parent: QWidget | None = None,
        google_lists: Sequence[RemoteList] = (),
    ) -> None:
        super().__init__(parent)
        self._timer = timer
        self.setWindowTitle(f"Edit timer: {timer.name}")

        self._name = QLineEdit()
        self._group = QComboBox()
        self._group.setEditable(True)
        self._group.setInsertPolicy(QComboBox.InsertPolicy.NoInsert)
        self._group.addItem("")
        self._group.addItems(list(groups))
        self._group.lineEdit().setPlaceholderText("No group: pick one or type a new name")
        self._list = list_combo(  # Google timers: the task's list
            google_lists,
            timer.google_list_id,
            fallback=RemoteList(timer.google_list_id or "", timer.google_list_title or "")
            if timer.is_google
            else None,
        )
        self._due = DueDateEdit(timer.due)
        self._work = spin_box(MINUTES_RANGE, " min")
        self._short_break = spin_box(MINUTES_RANGE, " min")
        self._long_break = spin_box(MINUTES_RANGE, " min")
        self._sessions = spin_box(SESSIONS_RANGE)
        self._auto_start_breaks = QCheckBox("Auto-start breaks")
        self._auto_start_work = QCheckBox("Auto-start work sessions")
        self._alarm = QComboBox()
        for name in ALARM_SOUNDS:
            self._alarm.addItem(name.capitalize(), name)
        preview_button = QPushButton("Preview")
        preview_button.clicked.connect(
            lambda: self.preview_requested.emit(self._alarm.currentData())
        )

        alarm_row = QHBoxLayout()
        alarm_row.addWidget(self._alarm, stretch=1)
        alarm_row.addWidget(preview_button)

        form = QFormLayout()
        form.addRow("Name", self._name)
        form.addRow("Group", self._group)
        form.addRow("List", self._list)
        form.addRow("", self._due)
        form.addRow("Work", self._work)
        form.addRow("Short break", self._short_break)
        form.addRow("Long break", self._long_break)
        form.addRow("Sessions before long break", self._sessions)
        form.addRow(self._auto_start_breaks)
        form.addRow(self._auto_start_work)
        form.addRow("Alarm sound", alarm_row)

        buttons = dialog_buttons(self, restore_defaults=True)
        restore = buttons.button(QDialogButtonBox.StandardButton.RestoreDefaults)
        restore.setToolTip("Reset this timer's durations and alarm. Keeps its name and list.")
        restore.clicked.connect(self._restore_defaults)

        layout = QVBoxLayout(self)
        layout.addLayout(form)
        layout.addWidget(buttons)

        # Google timers belong to a Google list and may have a due date; local ones have a group.
        form.setRowVisible(self._group, not timer.is_google)
        form.setRowVisible(self._list, timer.is_google)
        form.setRowVisible(self._due, timer.is_google)
        if timer.is_google:
            self._name.setToolTip("Also renames the task in Google Tasks")
        self._name.setText(timer.name)
        self._group.setCurrentText(timer.group or "")
        self._load(timer)

    def _restore_defaults(self) -> None:
        self._load(TimerSettings())

    def _load(self, timer: TimerSettings) -> None:
        """Fill in the durations and alarm (not the name, group, list or due date)."""
        self._work.setValue(timer.work_min)
        self._short_break.setValue(timer.short_break_min)
        self._long_break.setValue(timer.long_break_min)
        self._sessions.setValue(timer.sessions_before_long_break)
        self._auto_start_breaks.setChecked(timer.auto_start_breaks)
        self._auto_start_work.setChecked(timer.auto_start_work)
        self._alarm.setCurrentIndex(self._alarm.findData(timer.alarm_sound))

    def settings(self) -> TimerSettings:
        """The edited timer. For a Google timer, name, list and due are what the user wants;
        the caller sends them to Google."""
        if self._timer.is_google:
            identity = {
                "name": self._name.text().strip() or self._timer.name,
                "google_list_id": self._list.currentData(),
                "google_list_title": self._list.currentText(),
                "due": self._due.value(),
            }
        else:
            identity = {"name": self._name.text(), "group": self._group.currentText()}
        return replace(
            self._timer,
            **identity,
            work_min=self._work.value(),
            short_break_min=self._short_break.value(),
            long_break_min=self._long_break.value(),
            sessions_before_long_break=self._sessions.value(),
            auto_start_breaks=self._auto_start_breaks.isChecked(),
            auto_start_work=self._auto_start_work.isChecked(),
            alarm_sound=self._alarm.currentData(),
        ).clamped()
