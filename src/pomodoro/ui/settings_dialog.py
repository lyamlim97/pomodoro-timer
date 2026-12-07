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
    QSpinBox,
    QVBoxLayout,
    QWidget,
)

from pomodoro.core.settings import (
    SYNC_INTERVAL_RANGE,
    VOLUME_RANGE,
    GoogleSettings,
    SoundSettings,
)


class SettingsDialog(QDialog):
    """Edits the settings shared by all timers."""

    preview_requested = Signal(int)  # volume
    sign_in_requested = Signal()
    sign_out_requested = Signal()

    def __init__(
        self,
        sound: SoundSettings,
        google: GoogleSettings | None = None,
        parent: QWidget | None = None,
    ) -> None:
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

        self._google_status = QLabel()
        self._google_button = QPushButton()
        self._google_button.clicked.connect(self._on_google_button_clicked)
        self._sync_interval = QSpinBox()
        self._sync_interval.setRange(*SYNC_INTERVAL_RANGE)
        self._sync_interval.setSuffix(" min")
        self._sync_interval.setSpecialValueText("Off (manual refresh only)")
        self._sync_interval.setToolTip(
            "How often to fetch new and changed tasks from Google Tasks in the background.\n"
            "This is not a pomodoro timer setting."
        )
        self._signed_in = False

        google_row = QHBoxLayout()
        google_row.addWidget(self._google_status, stretch=1)
        google_row.addWidget(self._google_button)

        form = QFormLayout()
        form.addRow(self._sound_enabled)
        form.addRow("Volume", volume_row)
        form.addRow("Google Tasks", google_row)
        form.addRow("Check Google Tasks every", self._sync_interval)

        buttons = QDialogButtonBox(
            QDialogButtonBox.StandardButton.Ok
            | QDialogButtonBox.StandardButton.Cancel
            | QDialogButtonBox.StandardButton.RestoreDefaults
        )
        buttons.accepted.connect(self.accept)
        buttons.rejected.connect(self.reject)
        buttons.button(QDialogButtonBox.StandardButton.RestoreDefaults).clicked.connect(
            lambda: self._load(SoundSettings(), GoogleSettings())
        )

        layout = QVBoxLayout(self)
        layout.addLayout(form)
        layout.addWidget(buttons)

        self.set_google_state(available=False, signed_in=False)
        self._load(sound, google or GoogleSettings())

    def set_google_state(self, *, available: bool, signed_in: bool) -> None:
        """Show whether Google sign-in is configured and whether the user is signed in."""
        self._signed_in = signed_in
        self._google_status.setText("Signed in" if signed_in else "Not signed in")
        self._google_button.setText("Sign out" if signed_in else "Sign in…")
        self._google_button.setEnabled(available or signed_in)
        self._google_button.setToolTip(
            "" if available else "Google sign-in is not set up in this build"
        )

    def _on_google_button_clicked(self) -> None:
        if self._signed_in:
            self.sign_out_requested.emit()
        else:
            self._google_status.setText("Waiting for the browser…")
            self.sign_in_requested.emit()

    def _load(self, sound: SoundSettings, google: GoogleSettings) -> None:
        self._sync_interval.setValue(google.sync_interval_min)
        self._sound_enabled.setChecked(sound.enabled)
        self._volume.setValue(sound.volume)
        self._volume.valueChanged.emit(sound.volume)  # refresh label even if unchanged
        self._volume.setEnabled(sound.enabled)

    def settings(self) -> SoundSettings:
        return SoundSettings(enabled=self._sound_enabled.isChecked(), volume=self._volume.value())

    def google_settings(self) -> GoogleSettings:
        return GoogleSettings(sync_interval_min=self._sync_interval.value())
