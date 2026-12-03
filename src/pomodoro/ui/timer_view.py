from datetime import date
from typing import Literal

from PySide6.QtCore import Qt, Signal
from PySide6.QtGui import QFont
from PySide6.QtWidgets import (
    QFrame,
    QHBoxLayout,
    QLabel,
    QPushButton,
    QVBoxLayout,
    QWidget,
)

from pomodoro.core.phases import Phase
from pomodoro.services.timer_service import TimerService
from pomodoro.ui.progress_ring import ProgressRing
from pomodoro.ui.theme import DUE_TODAY, MUTED, OVERDUE, PHASE_COLORS, primary_button_style

DueStatus = Literal["overdue", "today"] | None
DUE_COLORS = {"overdue": OVERDUE, "today": DUE_TODAY}


def format_due(due: str) -> str:
    """'2026-12-05' -> '5 Dec'; anything unparseable is shown as it is."""
    try:
        day = date.fromisoformat(due)
    except ValueError:
        return due
    return f"{day.day} {day:%b}"


def due_status(due: str | None, today: date | None = None) -> DueStatus:
    if not due:
        return None
    try:
        day = date.fromisoformat(due)
    except ValueError:
        return None
    today = today or date.today()
    if day < today:
        return "overdue"
    return "today" if day == today else None


def due_text(due: str | None, today: date | None = None) -> str:
    """'Overdue · 1 Dec', 'Due today' or 'Due 5 Dec'; empty without a due date."""
    if not due:
        return ""
    status = due_status(due, today)
    if status == "overdue":
        return f"Overdue · {format_due(due)}"
    if status == "today":
        return "Due today"
    return f"Due {format_due(due)}"


class TimerView(QWidget):
    """The ring card and controls for one timer. Can be pointed at a different timer."""

    settings_requested = Signal()

    def __init__(self, timer: TimerService | None = None, parent: QWidget | None = None) -> None:
        super().__init__(parent)
        self._timer: TimerService | None = None

        self._name_label = QLabel(alignment=Qt.AlignmentFlag.AlignCenter)
        self._name_label.setObjectName("timerName")
        name_font = self._name_label.font()
        name_font.setPointSize(13)
        name_font.setWeight(QFont.Weight.DemiBold)
        self._name_label.setFont(name_font)

        self._due_label = QLabel(alignment=Qt.AlignmentFlag.AlignCenter)
        self._due_label.setObjectName("dueLabel")
        self._due_label.setVisible(False)

        self._phase_label = QLabel(alignment=Qt.AlignmentFlag.AlignCenter)
        self._phase_label.setObjectName("phaseLabel")
        phase_font = self._phase_label.font()
        phase_font.setPointSize(10)
        phase_font.setWeight(QFont.Weight.DemiBold)
        phase_font.setLetterSpacing(QFont.SpacingType.AbsoluteSpacing, 2)
        self._phase_label.setFont(phase_font)

        self._ring = ProgressRing()
        self._cycle_label = QLabel(alignment=Qt.AlignmentFlag.AlignCenter)
        self._cycle_label.setObjectName("cycleLabel")

        card = QFrame()
        card.setObjectName("card")
        card_layout = QVBoxLayout(card)
        card_layout.setContentsMargins(24, 20, 24, 20)
        card_layout.setSpacing(12)
        card_layout.addWidget(self._name_label)
        card_layout.addWidget(self._due_label)
        card_layout.addWidget(self._phase_label)
        card_layout.addWidget(self._ring, stretch=1)
        card_layout.addWidget(self._cycle_label)

        self._start_button = QPushButton("Start")
        reset_button = QPushButton("Reset")
        skip_button = QPushButton("Skip")
        settings_button = QPushButton("⚙")
        settings_button.setObjectName("iconButton")
        settings_button.setToolTip("Settings (all timers)")
        settings_button.setAccessibleName("Settings")
        self._start_button.clicked.connect(lambda: self._timer.toggle())
        reset_button.clicked.connect(lambda: self._timer.reset())
        skip_button.clicked.connect(lambda: self._timer.skip())
        settings_button.clicked.connect(self.settings_requested)

        buttons = QHBoxLayout()
        buttons.setSpacing(8)
        buttons.addWidget(self._start_button, stretch=2)
        buttons.addWidget(reset_button, stretch=1)
        buttons.addWidget(skip_button, stretch=1)
        buttons.addWidget(settings_button)
        for button in (self._start_button, reset_button, skip_button, settings_button):
            button.setCursor(Qt.CursorShape.PointingHandCursor)

        layout = QVBoxLayout(self)
        layout.setContentsMargins(0, 0, 0, 0)
        layout.setSpacing(16)
        layout.addWidget(card, stretch=1)
        layout.addLayout(buttons)

        self.set_timer(timer)

    def set_timer(self, timer: TimerService | None, name: str = "") -> None:
        """Show `timer`, or detach from any timer when given None."""
        if self._timer is not None:
            self._timer.tick.disconnect(self._on_tick)
            self._timer.phase_changed.disconnect(self._on_phase_changed)
            self._timer.running_changed.disconnect(self._on_running_changed)
        self._timer = timer
        self.setEnabled(timer is not None)
        if timer is None:
            return
        timer.tick.connect(self._on_tick)
        timer.phase_changed.connect(self._on_phase_changed)
        timer.running_changed.connect(self._on_running_changed)
        self.set_name(name)
        self._on_phase_changed(timer.phase)
        self._on_tick(timer.remaining())
        self._on_running_changed(timer.is_running)

    def set_name(self, name: str) -> None:
        self._name_label.setText(name)
        self._name_label.setVisible(bool(name))

    def set_due(self, due: str | None) -> None:
        self._due_label.setText(due_text(due))
        self._due_label.setVisible(bool(due))
        color = DUE_COLORS.get(due_status(due), MUTED)
        self._due_label.setStyleSheet(f"color: {color};")

    def _on_tick(self, remaining_s: int) -> None:
        self._ring.set_state(remaining_s, self._timer.duration)

    def _on_phase_changed(self, phase: Phase) -> None:
        color = PHASE_COLORS[phase]
        self._phase_label.setText(phase.label.upper())
        self._ring.set_color(color)
        self._start_button.setStyleSheet(primary_button_style(color))
        done = self._timer.cycle_position
        total = self._timer.sessions_before_long_break
        self._cycle_label.setText("●" * done + "○" * (total - done))

    def _on_running_changed(self, running: bool) -> None:
        self._start_button.setText("Pause" if running else "Start")
