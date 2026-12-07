"""Make the native Windows title bar follow the dark theme.

The title bar is drawn by Windows, not Qt, so the stylesheet can't reach it. Instead each
window asks the Desktop Window Manager for a dark title bar; Windows 11 also accepts an
exact caption and text colour, so there it matches the app's background exactly.
Elsewhere (other platforms, older Windows) this does nothing.
"""

import ctypes
import sys

from PySide6.QtCore import QEvent, QObject
from PySide6.QtGui import QColor
from PySide6.QtWidgets import QApplication, QWidget

from pomodoro.ui.theme import BACKGROUND, FOREGROUND

# DwmSetWindowAttribute attributes.
DWMWA_USE_IMMERSIVE_DARK_MODE = 20  # Windows 10 20H1+ and Windows 11
DWMWA_USE_IMMERSIVE_DARK_MODE_OLD = 19  # Windows 10 1809-1909
DWMWA_CAPTION_COLOR = 35  # Windows 11 only
DWMWA_TEXT_COLOR = 36  # Windows 11 only


def _colorref(hex_color: str) -> int:
    color = QColor(hex_color)
    return color.red() | color.green() << 8 | color.blue() << 16


def _set_attribute(hwnd: int, attribute: int, value: int) -> bool:
    data = ctypes.c_int(value)
    result = ctypes.windll.dwmapi.DwmSetWindowAttribute(
        ctypes.c_void_p(hwnd), attribute, ctypes.byref(data), ctypes.sizeof(data)
    )
    return result == 0  # S_OK


def apply_dark_title_bar(window: QWidget) -> None:
    """Ask Windows to draw `window`'s title bar dark, in the theme's colours where it can."""
    if sys.platform != "win32":
        return
    hwnd = int(window.winId())
    if not _set_attribute(hwnd, DWMWA_USE_IMMERSIVE_DARK_MODE, 1):
        _set_attribute(hwnd, DWMWA_USE_IMMERSIVE_DARK_MODE_OLD, 1)
    # Refused before Windows 11; the dark mode above is the fallback.
    _set_attribute(hwnd, DWMWA_CAPTION_COLOR, _colorref(BACKGROUND))
    _set_attribute(hwnd, DWMWA_TEXT_COLOR, _colorref(FOREGROUND))


class DarkTitleBars(QObject):
    """App-wide event filter: every window, dialogs and message boxes included, gets a
    dark title bar as it is shown (before Windows first paints its frame)."""

    def eventFilter(self, watched: QObject, event: QEvent) -> bool:  # noqa: N802 (Qt override)
        if event.type() == QEvent.Type.Show and isinstance(watched, QWidget) and watched.isWindow():
            apply_dark_title_bar(watched)
        return False


def install(app: QApplication) -> DarkTitleBars:
    """Install the filter on `app`, which owns it; returned so it can be removed again."""
    title_bars = DarkTitleBars(app)
    app.installEventFilter(title_bars)
    return title_bars
