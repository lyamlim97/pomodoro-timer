import uuid
from dataclasses import dataclass, field, replace

from pomodoro.core.phases import Durations

MINUTES_RANGE = (1, 120)
SESSIONS_RANGE = (1, 10)
VOLUME_RANGE = (0, 100)
ALARM_SOUNDS = ("bell", "chime", "digital")
DEFAULT_TIMER_NAME = "Pomodoro"


def clamp(value: int, bounds: tuple[int, int]) -> int:
    low, high = bounds
    return max(low, min(high, value))


def new_timer_id() -> str:
    return uuid.uuid4().hex


@dataclass(frozen=True)
class TimerSettings:
    id: str = field(default_factory=new_timer_id)
    name: str = DEFAULT_TIMER_NAME
    group: str | None = None
    work_min: int = 25
    short_break_min: int = 5
    long_break_min: int = 15
    sessions_before_long_break: int = 4
    auto_start_breaks: bool = False
    auto_start_work: bool = False
    alarm_sound: str = "bell"

    def clamped(self) -> "TimerSettings":
        return replace(
            self,
            name=self.name.strip() or DEFAULT_TIMER_NAME,
            group=(self.group or "").strip() or None,
            work_min=clamp(self.work_min, MINUTES_RANGE),
            short_break_min=clamp(self.short_break_min, MINUTES_RANGE),
            long_break_min=clamp(self.long_break_min, MINUTES_RANGE),
            sessions_before_long_break=clamp(self.sessions_before_long_break, SESSIONS_RANGE),
            alarm_sound=self.alarm_sound if self.alarm_sound in ALARM_SOUNDS else ALARM_SOUNDS[0],
        )

    def to_durations(self) -> Durations:
        return Durations(
            work_s=self.work_min * 60,
            short_break_s=self.short_break_min * 60,
            long_break_s=self.long_break_min * 60,
            sessions_before_long_break=self.sessions_before_long_break,
        )


@dataclass(frozen=True)
class SoundSettings:
    enabled: bool = True
    volume: int = 80

    def clamped(self) -> "SoundSettings":
        return replace(self, volume=clamp(self.volume, VOLUME_RANGE))


@dataclass(frozen=True)
class AppSettings:
    timers: tuple[TimerSettings, ...] = ()
    selected_id: str | None = None
    sound: SoundSettings = SoundSettings()

    @classmethod
    def default(cls) -> "AppSettings":
        """First-launch settings: a single default timer."""
        timer = TimerSettings()
        return cls(timers=(timer,), selected_id=timer.id)
