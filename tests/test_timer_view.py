from datetime import date, timedelta

import pytest

from pomodoro.core.phases import Durations, Phase
from pomodoro.services.timer_service import TimerService
from pomodoro.ui.formatting import due_status, due_text
from pomodoro.ui.theme import DUE_TODAY, MUTED, OVERDUE, PHASE_COLORS
from pomodoro.ui.timer_view import TimerView

TODAY = date(2026, 12, 3)


@pytest.fixture
def timer(qtbot):
    return TimerService(Durations(work_s=10, short_break_s=3, long_break_s=6))


@pytest.fixture
def view(qtbot, timer):
    widget = TimerView(timer)
    qtbot.addWidget(widget)
    return widget


def test_start_button_toggles_label(view, timer):
    assert view._start_button.text() == "Start"
    timer.start()
    assert view._start_button.text() == "Pause"
    timer.pause()
    assert view._start_button.text() == "Start"


def test_ring_color_follows_phase(view, timer):
    assert view._ring.color() == PHASE_COLORS[Phase.WORK]
    timer.skip()
    assert view._ring.color() == PHASE_COLORS[timer.phase]
    assert timer.phase is not Phase.WORK


def test_phase_label_is_uppercase(view):
    assert view._phase_label.text() == "WORK"


def test_set_timer_rebinds_signals(qtbot, view, timer):
    other = TimerService(Durations(work_s=20))
    view.set_timer(other, "Other")
    assert view._name_label.text() == "Other"
    assert view._ring._text == "00:20"

    timer.start()  # the old timer no longer drives the view
    assert view._start_button.text() == "Start"
    view._start_button.click()  # the button now drives the new timer
    assert other.is_running
    other.pause()
    timer.pause()


def test_set_timer_shows_running_state(qtbot, view):
    running = TimerService(Durations(work_s=20))
    running.start()
    view.set_timer(running)
    assert view._start_button.text() == "Pause"
    running.pause()


def test_view_without_timer_is_disabled(qtbot, view, timer):
    view.set_timer(None)
    assert not view.isEnabled()
    timer.start()  # detached: no longer drives the view
    assert view._start_button.text() == "Start"
    timer.pause()
    view.set_timer(timer)
    assert view.isEnabled()


@pytest.mark.parametrize(
    ("due", "status", "text"),
    [
        (None, None, ""),
        ("2026-12-01", "overdue", "Overdue · 1 Dec"),
        ("2026-12-03", "today", "Due today"),
        ("2026-12-05", None, "Due 5 Dec"),
        ("not a date", None, "Due not a date"),
    ],
)
def test_due_status_and_text(due, status, text):
    assert due_status(due, TODAY) == status
    assert due_text(due, TODAY) == text


def test_due_label_colour(view):
    today = date.today()
    view.set_due((today - timedelta(days=1)).isoformat())
    assert OVERDUE in view._due_label.styleSheet()
    view.set_due(today.isoformat())
    assert DUE_TODAY in view._due_label.styleSheet()
    view.set_due((today + timedelta(days=9)).isoformat())
    assert MUTED in view._due_label.styleSheet()
    view.set_due(None)
    assert view._due_label.isHidden()
