from collections.abc import Sequence

from PySide6.QtWidgets import (
    QDialog,
    QDialogButtonBox,
    QFormLayout,
    QLineEdit,
    QVBoxLayout,
    QWidget,
)

from pomodoro.core.google_merge import RemoteList
from pomodoro.ui.due_date_edit import DueDateEdit
from pomodoro.ui.widgets import dialog_buttons, list_combo


class NewTaskDialog(QDialog):
    """Asks for a new Google task: title, list and an optional due date."""

    def __init__(
        self,
        lists: Sequence[RemoteList],
        default_list_id: str = "",
        parent: QWidget | None = None,
    ) -> None:
        super().__init__(parent)
        self.setWindowTitle("New Google task")
        self.setMinimumWidth(360)
        self._lists = list(lists)

        self._title = QLineEdit()
        self._title.setPlaceholderText("What needs doing?")
        self._list = list_combo(self._lists, default_list_id)
        self._due = DueDateEdit()

        form = QFormLayout()
        form.addRow("Title", self._title)
        form.addRow("List", self._list)
        form.addRow("", self._due)

        buttons = dialog_buttons(self)
        self._ok = buttons.button(QDialogButtonBox.StandardButton.Ok)
        self._ok.setText("Create")
        self._title.textChanged.connect(lambda text: self._ok.setEnabled(bool(text.strip())))
        self._ok.setEnabled(False)

        layout = QVBoxLayout(self)
        layout.addLayout(form)
        layout.addWidget(buttons)

    def task_list(self) -> RemoteList:
        return self._lists[self._list.currentIndex()]

    def title(self) -> str:
        return self._title.text().strip()

    def due(self) -> str | None:
        return self._due.value()
