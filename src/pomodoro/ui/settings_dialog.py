from PySide6.QtCore import Qt, Signal
from PySide6.QtWidgets import (
    QCheckBox,
    QDialog,
    QDialogButtonBox,
    QFormLayout,
    QHBoxLayout,
    QLabel,
    QPushButton,
    QSlider,
    QVBoxLayout,
    QWidget,
)

from pomodoro.core.settings import VOLUME_RANGE, SoundSettings


class SettingsDialog(QDialog):
    """Edits the settings shared by all timers."""

    preview_requested = Signal(int)  # volume

    def __init__(self, sound: SoundSettings, parent: QWidget | None = None) -> None:
        super().__init__(parent)
        self.setWindowTitle("Settings")

        self._sound_enabled = QCheckBox("Play alarm when a session ends")
        self._volume = QSlider(Qt.Orientation.Horizontal)
        self._volume.setRange(*VOLUME_RANGE)
        volume_label = QLabel()
        volume_label.setMinimumWidth(36)
        self._volume.valueChanged.connect(lambda value: volume_label.setText(f"{value}%"))
        preview_button = QPushButton("Preview")
        preview_button.clicked.connect(lambda: self.preview_requested.emit(self._volume.value()))
        self._sound_enabled.toggled.connect(self._volume.setEnabled)

        volume_row = QHBoxLayout()
        volume_row.addWidget(self._volume, stretch=1)
        volume_row.addWidget(volume_label)
        volume_row.addWidget(preview_button)

        form = QFormLayout()
        form.addRow(self._sound_enabled)
        form.addRow("Volume", volume_row)

        buttons = QDialogButtonBox(
            QDialogButtonBox.StandardButton.Ok
            | QDialogButtonBox.StandardButton.Cancel
            | QDialogButtonBox.StandardButton.RestoreDefaults
        )
        buttons.accepted.connect(self.accept)
        buttons.rejected.connect(self.reject)
        buttons.button(QDialogButtonBox.StandardButton.RestoreDefaults).clicked.connect(
            lambda: self._load(SoundSettings())
        )

        layout = QVBoxLayout(self)
        layout.addLayout(form)
        layout.addWidget(buttons)

        self._load(sound)

    def _load(self, sound: SoundSettings) -> None:
        self._sound_enabled.setChecked(sound.enabled)
        self._volume.setValue(sound.volume)
        self._volume.valueChanged.emit(sound.volume)  # refresh label even if unchanged
        self._volume.setEnabled(sound.enabled)

    def settings(self) -> SoundSettings:
        return SoundSettings(enabled=self._sound_enabled.isChecked(), volume=self._volume.value())
