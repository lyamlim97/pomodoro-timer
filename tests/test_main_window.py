import pytest

from pomodoro.core.phases import Durations, Phase
from pomodoro.services.timer_service import TimerService
from pomodoro.ui.main_window import MainWindow
from pomodoro.ui.theme import PHASE_COLORS


@pytest.fixture
def timer(qtbot):
    return TimerService(Durations(work_s=10, short_break_s=3, long_break_s=6))


@pytest.fixture
def window(qtbot, timer):
    win = MainWindow(timer)
    qtbot.addWidget(win)
    return win


def test_start_button_toggles_label(window, timer):
    assert window._start_button.text() == "Start"
    timer.start()
    assert window._start_button.text() == "Pause"
    timer.pause()
    assert window._start_button.text() == "Start"


def test_ring_color_follows_phase(window, timer):
    assert window._ring.color() == PHASE_COLORS[Phase.WORK]
    timer.skip()
    assert window._ring.color() == PHASE_COLORS[timer.phase]
    assert timer.phase is not Phase.WORK


def test_phase_label_is_uppercase(window):
    assert window._phase_label.text() == "WORK"
