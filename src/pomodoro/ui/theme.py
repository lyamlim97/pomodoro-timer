from PySide6.QtGui import QColor

from pomodoro.core.phases import Phase

BACKGROUND = "#15171e"
CARD = "#1f2330"
FOREGROUND = "#eef0f5"
MUTED = "#8a90a2"
TRACK = "#2c3142"
BUTTON = "#2a2f3e"
BUTTON_HOVER = "#353b4d"
OVERDUE = "#ff6b6b"
DUE_TODAY = "#f5b544"
DONE = "#3ecf8e"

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
QLabel#phaseLabel, QLabel#cycleLabel, QLabel#emptyLabel, QLabel#dueLabel {{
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
QSpinBox, QComboBox, QLineEdit, QDateEdit {{
    background-color: {CARD};
    border: 1px solid {TRACK};
    border-radius: 6px;
    padding: 4px 8px;
    selection-background-color: {TRACK};
    selection-color: {FOREGROUND};
}}
QTreeWidget#timerList {{
    background-color: {CARD};
    border: none;
    border-radius: 16px;
    padding: 6px;
    outline: none;
    show-decoration-selected: 0;
    selection-background-color: transparent;
}}
QTreeWidget#timerList::item {{
    border-radius: 10px;
    padding: 8px 10px;
    margin: 2px 0;
}}
QTreeWidget#timerList::item:selected {{
    background-color: {TRACK};
    color: {FOREGROUND};
}}
QTreeWidget#timerList::item:hover:!selected {{
    background-color: {BUTTON};
}}
QTreeWidget#timerList::branch, QTreeWidget#timerList::branch:selected {{
    background: transparent;
}}
QTreeWidget#timerList::indicator {{
    width: 14px;
    height: 14px;
    border: 2px solid {MUTED};
    border-radius: 9px;
    margin-right: 6px;
}}
QTreeWidget#timerList::indicator:hover {{
    border-color: {DONE};
}}
QTreeWidget#timerList::indicator:checked {{
    background-color: {DONE};
    border-color: {DONE};
}}
QMenu {{
    background-color: {CARD};
    color: {FOREGROUND};
    border: 1px solid {TRACK};
    border-radius: 8px;
    padding: 4px;
}}
QMenu::item {{
    background: transparent;
    padding: 6px 24px 6px 24px;
    border-radius: 6px;
}}
QMenu::item:selected {{
    background-color: {TRACK};
}}
QMenu::item:disabled {{
    color: {MUTED};
}}
QMenu::separator {{
    height: 1px;
    background: {TRACK};
    margin: 4px 8px;
}}
QPushButton#compactButton {{
    padding: 6px 10px;
    border-radius: 14px;
}}
QDateEdit:disabled {{
    color: {MUTED};
}}
QCalendarWidget QWidget {{
    background-color: {CARD};
    alternate-background-color: {CARD};
}}
QLabel#sectionLabel {{
    color: {MUTED};
    font-size: 11px;
    font-weight: 600;
    letter-spacing: 1px;
}}
QPushButton#sectionButton {{
    font-family: "Segoe UI Symbol", "DejaVu Sans", sans-serif;
    font-size: 12px;
    padding: 2px 10px;
    min-height: 0px;
    border-radius: 10px;
}}
QPushButton#sectionButton:checked {{
    background-color: {TRACK};
    color: {DONE};
}}
QSplitter::handle {{
    background: transparent;
}}
QSplitter::handle:vertical {{
    height: 12px;
}}
QSplitter::handle:horizontal {{
    width: 16px;
}}
QSplitter::handle:hover {{
    background-color: {BUTTON};
    border-radius: 4px;
}}
QScrollBar:vertical {{
    background: transparent;
    width: 8px;
    margin: 8px 2px 8px 0;
}}
QScrollBar::handle:vertical {{
    background-color: {TRACK};
    border-radius: 3px;
    min-height: 24px;
}}
QScrollBar::add-line:vertical, QScrollBar::sub-line:vertical,
QScrollBar::add-page:vertical, QScrollBar::sub-page:vertical {{
    height: 0;
    background: transparent;
}}
QGroupBox {{
    border: 1px solid {TRACK};
    border-radius: 8px;
    margin-top: 14px;
    padding-top: 8px;
}}
QGroupBox::title {{
    subcontrol-origin: margin;
    left: 10px;
    color: {MUTED};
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
