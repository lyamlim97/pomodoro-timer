"""Text and colours for countdowns and due dates, shared by the list and the timer screen."""

from datetime import date
from typing import Literal

from pomodoro.ui.theme import DUE_TODAY, OVERDUE

type DueStatus = Literal["overdue", "today"] | None
DUE_COLORS = {"overdue": OVERDUE, "today": DUE_TODAY}


def format_mmss(seconds: int) -> str:
    minutes, secs = divmod(max(0, seconds), 60)
    return f"{minutes:02d}:{secs:02d}"


def parse_day(due: str | None) -> date | None:
    """The ISO date (YYYY-MM-DD) in `due`; None if there is none or it can't be read."""
    try:
        return date.fromisoformat(due) if due else None
    except ValueError:
        return None


def format_due(due: str) -> str:
    """'2026-12-05' -> '5 Dec'; anything unparseable is shown as it is."""
    day = parse_day(due)
    return due if day is None else f"{day.day} {day:%b}"


def due_status(due: str | None, today: date | None = None) -> DueStatus:
    day = parse_day(due)
    if day is None:
        return None
    today = today or date.today()
    if day < today:
        return "overdue"
    return "today" if day == today else None


def due_text(due: str | None, today: date | None = None) -> str:
    """'Overdue · 1 Dec', 'Due today' or 'Due 5 Dec'; empty without a due date."""
    if not due:
        return ""
    status = due_status(due, today)
    if status == "overdue":
        return f"Overdue · {format_due(due)}"
    if status == "today":
        return "Due today"
    return f"Due {format_due(due)}"
