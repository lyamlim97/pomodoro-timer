from PySide6.QtWidgets import QDialogButtonBox, QPushButton

from pomodoro.core.settings import GoogleSettings, SoundSettings
from pomodoro.ui.settings_dialog import SettingsDialog


def _dialog(qtbot, sound: SoundSettings) -> SettingsDialog:
    dialog = SettingsDialog(sound)
    qtbot.addWidget(dialog)
    return dialog


def test_dialog_round_trips_settings(qtbot):
    sound = SoundSettings(enabled=False, volume=35)
    assert _dialog(qtbot, sound).settings() == sound


def test_has_no_timer_settings(qtbot):
    dialog = _dialog(qtbot, SoundSettings())
    assert not hasattr(dialog, "_work")
    assert not hasattr(dialog, "_alarm")


def test_volume_disabled_when_sound_off(qtbot):
    dialog = _dialog(qtbot, SoundSettings(enabled=False))
    assert not dialog._volume.isEnabled()
    dialog._sound_enabled.setChecked(True)
    assert dialog._volume.isEnabled()


def test_restore_defaults(qtbot):
    dialog = _dialog(qtbot, SoundSettings(enabled=False, volume=20))
    button_box = dialog.findChild(QDialogButtonBox)
    button_box.button(QDialogButtonBox.StandardButton.RestoreDefaults).click()
    assert dialog.settings() == SoundSettings()


def test_preview_emits_volume(qtbot):
    dialog = _dialog(qtbot, SoundSettings(volume=55))
    preview = next(b for b in dialog.findChildren(QPushButton) if b.text() == "Preview")
    with qtbot.waitSignal(dialog.preview_requested) as blocker:
        preview.click()
    assert blocker.args == [55]


def test_google_section(qtbot):
    dialog = SettingsDialog(SoundSettings(), GoogleSettings(sync_interval_min=15))
    qtbot.addWidget(dialog)
    assert dialog.google_settings() == GoogleSettings(sync_interval_min=15)
    assert not dialog._google_button.isEnabled()  # no client secret configured

    dialog.set_google_state(available=True, signed_in=False)
    with qtbot.waitSignal(dialog.sign_in_requested):
        dialog._google_button.click()

    dialog.set_google_state(available=True, signed_in=True)
    assert dialog._google_status.text() == "Signed in"
    with qtbot.waitSignal(dialog.sign_out_requested):
        dialog._google_button.click()
