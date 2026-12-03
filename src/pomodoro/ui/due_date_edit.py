from datetime import date

from PySide6.QtCore import QDate
from PySide6.QtWidgets import QCheckBox, QDateEdit, QHBoxLayout, QWidget


class DueDateEdit(QWidget):
    """An optional date: a checkbox turns the due date on, a calendar picks it."""

    def __init__(self, due: str | None = None, parent: QWidget | None = None) -> None:
        super().__init__(parent)
        self._enabled = QCheckBox("Due")
        self._date = QDateEdit()
        self._date.setCalendarPopup(True)
        self._date.setDisplayFormat("d MMM yyyy")
        self._enabled.toggled.connect(self._date.setEnabled)

        layout = QHBoxLayout(self)
        layout.setContentsMargins(0, 0, 0, 0)
        layout.addWidget(self._enabled)
        layout.addWidget(self._date, stretch=1)
        self.set_value(due)

    def set_value(self, due: str | None) -> None:
        try:
            day = date.fromisoformat(due) if due else None
        except ValueError:
            day = None
        self._enabled.setChecked(day is not None)
        self._date.setEnabled(day is not None)
        shown = day or date.today()
        self._date.setDate(QDate(shown.year, shown.month, shown.day))

    def value(self) -> str | None:
        """The ISO date (YYYY-MM-DD), or None for no due date."""
        if not self._enabled.isChecked():
            return None
        return self._date.date().toString("yyyy-MM-dd")
