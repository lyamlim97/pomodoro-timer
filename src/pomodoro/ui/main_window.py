from PySide6.QtCore import Qt, Signal
from PySide6.QtGui import QFont
from PySide6.QtWidgets import (
    QFrame,
    QHBoxLayout,
    QLabel,
    QMainWindow,
    QPushButton,
    QVBoxLayout,
    QWidget,
)

from pomodoro.core.phases import Phase
from pomodoro.services.timer_service import TimerService
from pomodoro.ui.progress_ring import ProgressRing
from pomodoro.ui.theme import PHASE_COLORS, primary_button_style


class MainWindow(QMainWindow):
    settings_requested = Signal()

    def __init__(self, timer: TimerService) -> None:
        super().__init__()
        self._timer = timer
        self.setWindowTitle("Pomodoro")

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
        card_layout.addWidget(self._phase_label)
        card_layout.addWidget(self._ring, stretch=1)
        card_layout.addWidget(self._cycle_label)

        self._start_button = QPushButton("Start")
        reset_button = QPushButton("Reset")
        skip_button = QPushButton("Skip")
        settings_button = QPushButton("⚙")
        settings_button.setObjectName("iconButton")
        settings_button.setToolTip("Settings")
        settings_button.setAccessibleName("Settings")
        self._start_button.clicked.connect(timer.toggle)
        reset_button.clicked.connect(timer.reset)
        skip_button.clicked.connect(timer.skip)
        settings_button.clicked.connect(self.settings_requested)

        buttons = QHBoxLayout()
        buttons.setSpacing(8)
        buttons.addWidget(self._start_button, stretch=2)
        buttons.addWidget(reset_button, stretch=1)
        buttons.addWidget(skip_button, stretch=1)
        buttons.addWidget(settings_button)
        for button in (self._start_button, reset_button, skip_button, settings_button):
            button.setCursor(Qt.CursorShape.PointingHandCursor)

        layout = QVBoxLayout()
        layout.setContentsMargins(20, 20, 20, 20)
        layout.setSpacing(16)
        layout.addWidget(card, stretch=1)
        layout.addLayout(buttons)

        central = QWidget()
        central.setLayout(layout)
        self.setCentralWidget(central)

        timer.tick.connect(self._on_tick)
        timer.phase_changed.connect(self._on_phase_changed)
        timer.running_changed.connect(self._on_running_changed)

        self._on_phase_changed(timer.phase)
        self._on_tick(timer.remaining())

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
