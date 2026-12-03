import os
import time
from collections.abc import Callable, Iterable
from dataclasses import replace

from PySide6.QtCore import QObject, Signal

from pomodoro.core.phases import Durations, Phase
from pomodoro.core.settings import TimerSettings
from pomodoro.services.timer_service import TimerService


def durations_for(settings: TimerSettings) -> Durations:
    """POMODORO_DEBUG_SECONDS=N shortens every phase to N seconds, for manual testing."""
    durations = settings.to_durations()
    debug = os.environ.get("POMODORO_DEBUG_SECONDS")
    if debug:
        seconds = int(debug)
        return Durations(
            work_s=seconds,
            short_break_s=seconds,
            long_break_s=seconds,
            sessions_before_long_break=durations.sessions_before_long_break,
        )
    return durations


class TimerManager(QObject):
    """Owns one TimerService per timer and keeps at most one of them running."""

    timers_changed = Signal()  # a timer was added or removed
    timer_changed = Signal(str)  # a timer's settings, phase, countdown or running state changed
    phase_finished = Signal(str, Phase)

    def __init__(
        self,
        timers: Iterable[TimerSettings] = (),
        clock: Callable[[], float] = time.monotonic,
        parent: QObject | None = None,
    ) -> None:
        super().__init__(parent)
        self._clock = clock
        self._settings: dict[str, TimerSettings] = {}
        self._timers: dict[str, TimerService] = {}
        for settings in timers:
            self._create(settings)

    def ids(self) -> list[str]:
        return list(self._settings)

    def all_settings(self) -> tuple[TimerSettings, ...]:
        return tuple(self._settings.values())

    def groups(self) -> list[str]:
        """Names of the groups in use, sorted case-insensitively."""
        return sorted({s.group for s in self._settings.values() if s.group}, key=str.casefold)

    def settings(self, timer_id: str) -> TimerSettings:
        return self._settings[timer_id]

    def timer(self, timer_id: str) -> TimerService:
        return self._timers[timer_id]

    def add(self, settings: TimerSettings) -> TimerService:
        if settings.id in self._settings:
            raise ValueError(f"timer {settings.id} already exists")
        timer = self._create(settings)
        self.timers_changed.emit()
        return timer

    def remove(self, timer_id: str) -> bool:
        if timer_id not in self._settings:
            return False
        timer = self._timers.pop(timer_id)
        del self._settings[timer_id]
        timer.pause()
        timer.deleteLater()
        self.timers_changed.emit()
        return True

    def update(self, settings: TimerSettings) -> None:
        """Apply new settings to an existing timer, keeping its elapsed time."""
        self._settings[settings.id] = settings
        self._configure(self._timers[settings.id], settings)
        self.timer_changed.emit(settings.id)

    def set_group(self, timer_id: str, group: str | None) -> None:
        self.update(replace(self._settings[timer_id], group=group).clamped())

    def rename_group(self, old: str, new: str | None) -> None:
        """Move every timer in group `old` to `new` (None ungroups them)."""
        for timer_id, settings in list(self._settings.items()):
            if settings.group == old:
                self.set_group(timer_id, new)

    def _create(self, settings: TimerSettings) -> TimerService:
        timer = TimerService(durations_for(settings), clock=self._clock, parent=self)
        self._configure(timer, settings)
        timer_id = settings.id
        timer.running_changed.connect(lambda running: self._on_running_changed(timer_id, running))
        timer.tick.connect(lambda _remaining: self.timer_changed.emit(timer_id))
        timer.phase_changed.connect(lambda _phase: self.timer_changed.emit(timer_id))
        timer.phase_finished.connect(lambda phase: self.phase_finished.emit(timer_id, phase))
        self._settings[timer_id] = settings
        self._timers[timer_id] = timer
        return timer

    @staticmethod
    def _configure(timer: TimerService, settings: TimerSettings) -> None:
        timer.configure(
            durations_for(settings),
            auto_start_breaks=settings.auto_start_breaks,
            auto_start_work=settings.auto_start_work,
        )

    def _on_running_changed(self, timer_id: str, running: bool) -> None:
        if running:
            for other_id, other in self._timers.items():
                if other_id != timer_id:
                    other.pause()
        self.timer_changed.emit(timer_id)
