"""Small widget factories for patterns repeated across the UI."""

from collections.abc import Iterable

from PySide6.QtCore import Qt
from PySide6.QtWidgets import QComboBox, QDialog, QDialogButtonBox, QPushButton, QSpinBox

from pomodoro.core.google_merge import RemoteList

UNTITLED_LIST = "Untitled list"


def button(
    text: str,
    *,
    object_name: str = "",
    tooltip: str = "",
    accessible_name: str = "",
    checkable: bool = False,
) -> QPushButton:
    """A push button with the pointing-hand cursor."""
    widget = QPushButton(text)
    widget.setCursor(Qt.CursorShape.PointingHandCursor)
    widget.setObjectName(object_name)
    widget.setToolTip(tooltip)
    widget.setAccessibleName(accessible_name)
    widget.setCheckable(checkable)
    return widget


def settings_button() -> QPushButton:
    """The ⚙ button that opens the settings shared by all timers."""
    return button(
        "⚙", object_name="iconButton", tooltip="Settings (all timers)", accessible_name="Settings"
    )


def spin_box(bounds: tuple[int, int], suffix: str = "") -> QSpinBox:
    spin = QSpinBox()
    spin.setRange(*bounds)
    spin.setSuffix(suffix)
    return spin


def dialog_buttons(dialog: QDialog, *, restore_defaults: bool = False) -> QDialogButtonBox:
    """OK and Cancel (and optionally Restore Defaults), wired to accept and reject `dialog`."""
    standard = QDialogButtonBox.StandardButton
    which = standard.Ok | standard.Cancel
    if restore_defaults:
        which |= standard.RestoreDefaults
    buttons = QDialogButtonBox(which)
    buttons.accepted.connect(dialog.accept)
    buttons.rejected.connect(dialog.reject)
    return buttons


def list_combo(
    lists: Iterable[RemoteList], selected_id: str | None, *, fallback: RemoteList | None = None
) -> QComboBox:
    """A choice of Google list, each item's data its list id, with `selected_id` chosen.

    `fallback` is added when its list is not among `lists` (e.g. not fetched yet).
    """
    combo = QComboBox()
    for remote in lists:
        combo.addItem(remote.title or UNTITLED_LIST, remote.list_id)
    if fallback is not None and combo.findData(fallback.list_id) < 0:
        combo.addItem(fallback.title or UNTITLED_LIST, fallback.list_id)
    combo.setCurrentIndex(max(combo.findData(selected_id), 0))
    return combo
