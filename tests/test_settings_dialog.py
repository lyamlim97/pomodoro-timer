from PySide6.QtWidgets import QDialogButtonBox, QPushButton

from pomodoro.core.settings import Settings
from pomodoro.ui.settings_dialog import SettingsDialog


def test_dialog_round_trips_settings(qtbot):
    settings = Settings(work_min=40, sessions_before_long_break=2, auto_start_work=True)
    dialog = SettingsDialog(settings)
    qtbot.addWidget(dialog)
    assert dialog.settings() == settings


def test_restore_defaults(qtbot):
    dialog = SettingsDialog(Settings(work_min=40, auto_start_breaks=True))
    qtbot.addWidget(dialog)
    button_box = dialog.findChild(QDialogButtonBox)
    button_box.button(QDialogButtonBox.StandardButton.RestoreDefaults).click()
    assert dialog.settings() == Settings()


def test_sound_settings_round_trip(qtbot):
    settings = Settings(sound_enabled=False, volume=35, alarm_sound="chime")
    dialog = SettingsDialog(settings)
    qtbot.addWidget(dialog)
    assert dialog.settings() == settings


def test_preview_emits_selected_alarm_and_volume(qtbot):
    dialog = SettingsDialog(Settings(volume=55, alarm_sound="digital"))
    qtbot.addWidget(dialog)
    preview = next(b for b in dialog.findChildren(QPushButton) if b.text() == "Preview")
    with qtbot.waitSignal(dialog.preview_requested) as blocker:
        preview.click()
    assert blocker.args == ["digital", 55]
