from PySide6.QtGui import QColor

from pomodoro.core.phases import Phase

BACKGROUND = "#15171e"
CARD = "#1f2330"
FOREGROUND = "#eef0f5"
MUTED = "#8a90a2"
TRACK = "#2c3142"
BUTTON = "#2a2f3e"
BUTTON_HOVER = "#353b4d"

PHASE_COLORS = {
    Phase.WORK: QColor("#ff6b5e"),
    Phase.SHORT_BREAK: QColor("#3ecf8e"),
    Phase.LONG_BREAK: QColor("#5b8def"),
}

STYLESHEET = f"""
QMainWindow, QDialog {{
    background-color: {BACKGROUND};
}}
QWidget {{
    color: {FOREGROUND};
}}
QFrame#card {{
    background-color: {CARD};
    border-radius: 24px;
}}
QLabel {{
    background: transparent;
}}
QLabel#phaseLabel, QLabel#cycleLabel {{
    color: {MUTED};
}}
QPushButton {{
    background-color: {BUTTON};
    border: none;
    border-radius: 18px;
    padding: 8px 20px;
    min-height: 20px;
    font-weight: 600;
}}
QPushButton:hover {{
    background-color: {BUTTON_HOVER};
}}
QPushButton#iconButton {{
    font-family: "Segoe UI Symbol", "DejaVu Sans", sans-serif;
    font-size: 16px;
    padding: 8px 12px;
}}
QSpinBox, QComboBox, QLineEdit {{
    background-color: {CARD};
    border: 1px solid {TRACK};
    border-radius: 6px;
    padding: 4px 8px;
}}
QComboBox QAbstractItemView {{
    background-color: {CARD};
    selection-background-color: {TRACK};
}}
QToolTip {{
    background-color: {CARD};
    color: {FOREGROUND};
    border: 1px solid {TRACK};
}}
"""


def primary_button_style(color: QColor) -> str:
    return (
        f"QPushButton {{ background-color: {color.name()}; color: {BACKGROUND}; }}"
        f"QPushButton:hover {{ background-color: {color.lighter(115).name()}; }}"
    )
