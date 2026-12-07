import uuid
from collections.abc import Mapping
from dataclasses import dataclass, field, replace

from pomodoro.core.phases import Durations

MINUTES_RANGE = (1, 120)
SESSIONS_RANGE = (1, 10)
VOLUME_RANGE = (0, 100)
SYNC_INTERVAL_RANGE = (0, 240)  # minutes; 0 turns periodic sync off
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
    google_task_id: str | None = None
    google_list_id: str | None = None
    google_list_title: str | None = None
    due: str | None = None  # ISO date (YYYY-MM-DD) of a Google task
    done: bool = False  # a local timer ticked off; Google tasks are completed instead

    @property
    def is_google(self) -> bool:
        return self.google_task_id is not None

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
            google_task_id=self.google_task_id or None,
            google_list_id=self.google_list_id or None,
            google_list_title=self.google_list_title or None,
            due=self.due or None,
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
class GoogleSettings:
    sync_interval_min: int = 10
    show_completed: bool = False

    def clamped(self) -> "GoogleSettings":
        return replace(self, sync_interval_min=clamp(self.sync_interval_min, SYNC_INTERVAL_RANGE))


@dataclass(frozen=True)
class AppSettings:
    timers: tuple[TimerSettings, ...] = ()
    selected_id: str | None = None
    show_done: bool = False  # list local timers that are ticked off
    sound: SoundSettings = SoundSettings()
    google: GoogleSettings = GoogleSettings()
    window_geometry: str = ""  # the main window's size and position, as the UI encodes it
    # Google task ID -> that task's own timer settings, kept while its timer is gone.
    task_settings: Mapping[str, TimerSettings] = field(default_factory=dict)

    @classmethod
    def default(cls) -> "AppSettings":
        """First-launch settings: a single default timer."""
        timer = TimerSettings()
        return cls(timers=(timer,), selected_id=timer.id)
