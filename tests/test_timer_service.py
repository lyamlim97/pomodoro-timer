import pytest

from pomodoro.core.phases import Durations, Phase
from pomodoro.services.timer_service import TimerService


class FakeClock:
    def __init__(self) -> None:
        self.now = 1000.0

    def __call__(self) -> float:
        return self.now

    def advance(self, seconds: float) -> None:
        self.now += seconds


@pytest.fixture
def clock():
    return FakeClock()


@pytest.fixture
def timer(qtbot, clock):
    durations = Durations(work_s=10, short_break_s=3, long_break_s=6, sessions_before_long_break=2)
    return TimerService(durations, clock=clock)


def test_initial_state(timer):
    assert timer.phase is Phase.WORK
    assert not timer.is_running
    assert timer.remaining() == 10


def test_countdown_uses_clock(timer, clock):
    timer.start()
    clock.advance(4.2)
    assert timer.remaining() == 6


def test_pause_freezes_time(timer, clock, qtbot):
    timer.start()
    clock.advance(3)
    with qtbot.waitSignal(timer.running_changed) as blocker:
        timer.pause()
    assert blocker.args == [False]
    clock.advance(100)
    assert timer.remaining() == 7

    timer.start()
    clock.advance(2)
    assert timer.remaining() == 5


def test_start_twice_is_noop(timer, clock):
    timer.start()
    clock.advance(2)
    timer.start()
    assert timer.remaining() == 8


def test_reset_restores_full_duration_and_stops(timer, clock):
    timer.start()
    clock.advance(5)
    timer.reset()
    assert not timer.is_running
    assert timer.phase is Phase.WORK
    assert timer.remaining() == 10


def test_skip_moves_to_next_phase_without_finished_signal(timer, clock, qtbot):
    timer.start()
    clock.advance(5)
    with (
        qtbot.assertNotEmitted(timer.phase_finished),
        qtbot.waitSignal(timer.phase_changed) as blocker,
    ):
        timer.skip()
    assert blocker.args == [Phase.SHORT_BREAK]
    assert not timer.is_running
    assert timer.remaining() == 3


def test_phase_finishes_and_advances(timer, clock, qtbot):
    timer.start()
    clock.advance(10)
    with qtbot.waitSignal(timer.phase_finished, timeout=2000) as blocker:
        pass
    assert blocker.args == [Phase.WORK]
    assert timer.phase is Phase.SHORT_BREAK
    assert not timer.is_running
    assert timer.remaining() == 3


def test_long_break_after_configured_sessions(timer):
    phases = []
    for _ in range(4):
        timer.skip()
        phases.append(timer.phase)
    assert phases == [Phase.SHORT_BREAK, Phase.WORK, Phase.LONG_BREAK, Phase.WORK]


def _finish_phase(timer, clock, qtbot):
    clock.advance(timer.remaining())
    with qtbot.waitSignal(timer.phase_finished, timeout=2000):
        pass


def test_no_auto_start_by_default(timer, clock, qtbot):
    timer.start()
    _finish_phase(timer, clock, qtbot)
    assert not timer.is_running


def test_auto_start_breaks_only(timer, clock, qtbot):
    timer.configure(timer_durations(), auto_start_breaks=True, auto_start_work=False)
    timer.start()
    _finish_phase(timer, clock, qtbot)
    assert timer.phase is Phase.SHORT_BREAK
    assert timer.is_running
    _finish_phase(timer, clock, qtbot)
    assert timer.phase is Phase.WORK
    assert not timer.is_running


def test_auto_start_work(timer, clock, qtbot):
    timer.configure(timer_durations(), auto_start_breaks=False, auto_start_work=True)
    timer.skip()  # now on a short break
    timer.start()
    _finish_phase(timer, clock, qtbot)
    assert timer.phase is Phase.WORK
    assert timer.is_running


def test_configure_applies_live_and_keeps_elapsed(timer, clock, qtbot):
    timer.start()
    clock.advance(4)
    with qtbot.waitSignal(timer.phase_changed):
        timer.configure(
            Durations(work_s=20, short_break_s=3, long_break_s=6, sessions_before_long_break=2),
            auto_start_breaks=False,
            auto_start_work=False,
        )
    assert timer.is_running
    assert timer.remaining() == 16


def test_configure_shorter_than_elapsed_finishes_phase(timer, clock, qtbot):
    timer.start()
    clock.advance(8)
    timer.configure(
        Durations(work_s=5, short_break_s=3, long_break_s=6, sessions_before_long_break=2),
        auto_start_breaks=False,
        auto_start_work=False,
    )
    with qtbot.waitSignal(timer.phase_finished, timeout=2000) as blocker:
        pass
    assert blocker.args == [Phase.WORK]


def timer_durations():
    return Durations(work_s=10, short_break_s=3, long_break_s=6, sessions_before_long_break=2)
