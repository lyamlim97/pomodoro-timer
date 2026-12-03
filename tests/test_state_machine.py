import pytest

from pomodoro.core.phases import Durations, Phase
from pomodoro.core.state_machine import PomodoroStateMachine


def test_starts_on_work():
    machine = PomodoroStateMachine()
    assert machine.phase is Phase.WORK
    assert machine.cycle_position == 0


def test_full_cycle_order():
    machine = PomodoroStateMachine(sessions_before_long_break=3)
    sequence = [machine.advance() for _ in range(6)]
    assert sequence == [
        Phase.SHORT_BREAK,
        Phase.WORK,
        Phase.SHORT_BREAK,
        Phase.WORK,
        Phase.LONG_BREAK,
        Phase.WORK,
    ]


def test_cycle_position_counts_work_and_resets_after_long_break():
    machine = PomodoroStateMachine(sessions_before_long_break=2)
    machine.advance()  # work -> short
    assert machine.cycle_position == 1
    machine.advance()  # short -> work
    machine.advance()  # work -> long
    assert machine.cycle_position == 2
    machine.advance()  # long -> work
    assert machine.cycle_position == 0


def test_single_session_cycle_always_long_break():
    machine = PomodoroStateMachine(sessions_before_long_break=1)
    assert machine.advance() is Phase.LONG_BREAK


def test_reset_cycle():
    machine = PomodoroStateMachine()
    machine.advance()
    machine.reset_cycle()
    assert machine.phase is Phase.WORK
    assert machine.cycle_position == 0


def test_lowering_sessions_caps_cycle_position():
    machine = PomodoroStateMachine(sessions_before_long_break=4)
    for _ in range(5):  # three work sessions done, now on a short break
        machine.advance()
    machine.sessions_before_long_break = 2
    assert machine.cycle_position == 2
    machine.advance()  # break -> work
    assert machine.advance() is Phase.LONG_BREAK


def test_rejects_invalid_session_count():
    with pytest.raises(ValueError):
        PomodoroStateMachine(sessions_before_long_break=0)


def test_durations_for_phase():
    durations = Durations(work_s=10, short_break_s=2, long_break_s=5)
    assert durations.for_phase(Phase.WORK) == 10
    assert durations.for_phase(Phase.SHORT_BREAK) == 2
    assert durations.for_phase(Phase.LONG_BREAK) == 5
