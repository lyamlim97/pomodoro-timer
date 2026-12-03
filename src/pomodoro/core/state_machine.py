from pomodoro.core.phases import Phase


class PomodoroStateMachine:
    """Decides the phase sequence: work/short break, with a long break every N work sessions."""

    def __init__(self, sessions_before_long_break: int = 4) -> None:
        self._phase = Phase.WORK
        self._completed_work = 0
        self.sessions_before_long_break = sessions_before_long_break

    @property
    def phase(self) -> Phase:
        return self._phase

    @property
    def sessions_before_long_break(self) -> int:
        return self._sessions_before_long_break

    @sessions_before_long_break.setter
    def sessions_before_long_break(self, value: int) -> None:
        if value < 1:
            raise ValueError("sessions_before_long_break must be >= 1")
        self._sessions_before_long_break = value
        self._completed_work = min(self._completed_work, value)

    @property
    def cycle_position(self) -> int:
        """Work sessions completed in the current cycle (0..N)."""
        return self._completed_work

    def advance(self) -> Phase:
        if self._phase is Phase.WORK:
            self._completed_work += 1
            if self._completed_work >= self._sessions_before_long_break:
                self._phase = Phase.LONG_BREAK
            else:
                self._phase = Phase.SHORT_BREAK
        else:
            if self._phase is Phase.LONG_BREAK:
                self._completed_work = 0
            self._phase = Phase.WORK
        return self._phase

    def reset_cycle(self) -> None:
        self._phase = Phase.WORK
        self._completed_work = 0
