from PySide6.QtCore import Qt, Signal
from PySide6.QtWidgets import (
    QCheckBox,
    QComboBox,
    QDialog,
    QDialogButtonBox,
    QFormLayout,
    QHBoxLayout,
    QLabel,
    QPushButton,
    QSlider,
    QSpinBox,
    QVBoxLayout,
    QWidget,
)

from pomodoro.core.settings import (
    ALARM_SOUNDS,
    MINUTES_RANGE,
    SESSIONS_RANGE,
    VOLUME_RANGE,
    Settings,
)


def _spin_box(bounds: tuple[int, int], suffix: str = "") -> QSpinBox:
    spin = QSpinBox()
    spin.setRange(*bounds)
    spin.setSuffix(suffix)
    return spin


class SettingsDialog(QDialog):
    preview_requested = Signal(str, int)  # alarm name, volume

    def __init__(self, settings: Settings, parent: QWidget | None = None) -> None:
        super().__init__(parent)
        self.setWindowTitle("Settings")

        self._work = _spin_box(MINUTES_RANGE, " min")
        self._short_break = _spin_box(MINUTES_RANGE, " min")
        self._long_break = _spin_box(MINUTES_RANGE, " min")
        self._sessions = _spin_box(SESSIONS_RANGE)
        self._auto_start_breaks = QCheckBox("Auto-start breaks")
        self._auto_start_work = QCheckBox("Auto-start work sessions")

        self._sound_enabled = QCheckBox("Play alarm when a session ends")
        self._alarm = QComboBox()
        for name in ALARM_SOUNDS:
            self._alarm.addItem(name.capitalize(), name)
        self._volume = QSlider(Qt.Orientation.Horizontal)
        self._volume.setRange(*VOLUME_RANGE)
        volume_label = QLabel()
        volume_label.setMinimumWidth(36)
        self._volume.valueChanged.connect(lambda value: volume_label.setText(f"{value}%"))
        preview_button = QPushButton("Preview")
        preview_button.clicked.connect(
            lambda: self.preview_requested.emit(self._alarm.currentData(), self._volume.value())
        )
        self._sound_enabled.toggled.connect(self._alarm.setEnabled)
        self._sound_enabled.toggled.connect(self._volume.setEnabled)

        alarm_row = QHBoxLayout()
        alarm_row.addWidget(self._alarm, stretch=1)
        alarm_row.addWidget(preview_button)
        volume_row = QHBoxLayout()
        volume_row.addWidget(self._volume, stretch=1)
        volume_row.addWidget(volume_label)

        form = QFormLayout()
        form.addRow("Work", self._work)
        form.addRow("Short break", self._short_break)
        form.addRow("Long break", self._long_break)
        form.addRow("Sessions before long break", self._sessions)
        form.addRow(self._auto_start_breaks)
        form.addRow(self._auto_start_work)
        form.addRow(self._sound_enabled)
        form.addRow("Alarm sound", alarm_row)
        form.addRow("Volume", volume_row)

        buttons = QDialogButtonBox(
            QDialogButtonBox.StandardButton.Ok
            | QDialogButtonBox.StandardButton.Cancel
            | QDialogButtonBox.StandardButton.RestoreDefaults
        )
        buttons.accepted.connect(self.accept)
        buttons.rejected.connect(self.reject)
        buttons.button(QDialogButtonBox.StandardButton.RestoreDefaults).clicked.connect(
            lambda: self._load(Settings())
        )

        layout = QVBoxLayout(self)
        layout.addLayout(form)
        layout.addWidget(buttons)

        self._load(settings)

    def _load(self, settings: Settings) -> None:
        self._work.setValue(settings.work_min)
        self._short_break.setValue(settings.short_break_min)
        self._long_break.setValue(settings.long_break_min)
        self._sessions.setValue(settings.sessions_before_long_break)
        self._auto_start_breaks.setChecked(settings.auto_start_breaks)
        self._auto_start_work.setChecked(settings.auto_start_work)
        self._sound_enabled.setChecked(settings.sound_enabled)
        self._alarm.setCurrentIndex(self._alarm.findData(settings.alarm_sound))
        self._volume.setValue(settings.volume)
        self._volume.valueChanged.emit(settings.volume)  # refresh label even if unchanged
        self._alarm.setEnabled(settings.sound_enabled)
        self._volume.setEnabled(settings.sound_enabled)

    def settings(self) -> Settings:
        return Settings(
            work_min=self._work.value(),
            short_break_min=self._short_break.value(),
            long_break_min=self._long_break.value(),
            sessions_before_long_break=self._sessions.value(),
            auto_start_breaks=self._auto_start_breaks.isChecked(),
            auto_start_work=self._auto_start_work.isChecked(),
            sound_enabled=self._sound_enabled.isChecked(),
            volume=self._volume.value(),
            alarm_sound=self._alarm.currentData(),
        )
