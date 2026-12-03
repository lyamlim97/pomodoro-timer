import math
import time
from collections.abc import Callable

from PySide6.QtCore import QObject, QTimer, Signal

from pomodoro.core.phases import Durations, Phase
from pomodoro.core.state_machine import PomodoroStateMachine

TICK_INTERVAL_MS = 200


class TimerService(QObject):
    """Countdown for the current phase, driven by a monotonic clock so it never drifts."""

    tick = Signal(int)  # remaining whole seconds
    phase_changed = Signal(Phase)  # also re-emitted when the phase's configuration changes
    phase_finished = Signal(Phase)
    running_changed = Signal(bool)

    def __init__(
        self,
        durations: Durations | None = None,
        clock: Callable[[], float] = time.monotonic,
        parent: QObject | None = None,
        *,
        auto_start_breaks: bool = False,
        auto_start_work: bool = False,
    ) -> None:
        super().__init__(parent)
        self._durations = durations or Durations()
        self._clock = clock
        self._machine = PomodoroStateMachine(self._durations.sessions_before_long_break)
        self._auto_start_breaks = auto_start_breaks
        self._auto_start_work = auto_start_work
        self._elapsed_before_run = 0.0
        self._run_started_at: float | None = None

        self._timer = QTimer(self)
        self._timer.setInterval(TICK_INTERVAL_MS)
        self._timer.timeout.connect(self._on_timeout)

    def configure(
        self, durations: Durations, *, auto_start_breaks: bool, auto_start_work: bool
    ) -> None:
        """Apply new settings live. Time already elapsed in the current phase is kept."""
        self._durations = durations
        self._machine.sessions_before_long_break = durations.sessions_before_long_break
        self._auto_start_breaks = auto_start_breaks
        self._auto_start_work = auto_start_work
        self._emit_phase()

    @property
    def phase(self) -> Phase:
        return self._machine.phase

    @property
    def is_running(self) -> bool:
        return self._run_started_at is not None

    @property
    def cycle_position(self) -> int:
        return self._machine.cycle_position

    @property
    def sessions_before_long_break(self) -> int:
        return self._machine.sessions_before_long_break

    @property
    def duration(self) -> int:
        return self._durations.for_phase(self.phase)

    def elapsed(self) -> float:
        running = 0.0
        if self._run_started_at is not None:
            running = self._clock() - self._run_started_at
        return self._elapsed_before_run + running

    def remaining(self) -> int:
        return max(0, math.ceil(self.duration - self.elapsed()))

    def start(self) -> None:
        if self.is_running:
            return
        self._run_started_at = self._clock()
        self._timer.start()
        self.running_changed.emit(True)

    def pause(self) -> None:
        if not self.is_running:
            return
        self._elapsed_before_run = self.elapsed()
        self._run_started_at = None
        self._timer.stop()
        self.running_changed.emit(False)
        self.tick.emit(self.remaining())

    def toggle(self) -> None:
        if self.is_running:
            self.pause()
        else:
            self.start()

    def reset(self) -> None:
        """Restart the current phase from its full duration, stopped."""
        self._stop_and_clear()
        self.tick.emit(self.remaining())

    def skip(self) -> None:
        """Move to the next phase now, without emitting phase_finished."""
        self._stop_and_clear()
        self._machine.advance()
        self._emit_phase()

    def _on_timeout(self) -> None:
        remaining = self.remaining()
        self.tick.emit(remaining)
        if remaining <= 0:
            finished = self.phase
            self._stop_and_clear()
            self._machine.advance()
            self.phase_finished.emit(finished)
            self._emit_phase()
            if self._should_auto_start():
                self.start()

    def _should_auto_start(self) -> bool:
        if self.phase is Phase.WORK:
            return self._auto_start_work
        return self._auto_start_breaks

    def _stop_and_clear(self) -> None:
        was_running = self.is_running
        self._timer.stop()
        self._run_started_at = None
        self._elapsed_before_run = 0.0
        if was_running:
            self.running_changed.emit(False)

    def _emit_phase(self) -> None:
        self.phase_changed.emit(self.phase)
        self.tick.emit(self.remaining())
