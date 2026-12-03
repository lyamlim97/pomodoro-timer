import pytest

from pomodoro.core.phases import Durations, Phase
from pomodoro.services.timer_service import TimerService
from pomodoro.ui.theme import PHASE_COLORS
from pomodoro.ui.timer_view import TimerView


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
