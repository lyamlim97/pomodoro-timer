from dataclasses import dataclass, replace

from pomodoro.core.phases import Durations

MINUTES_RANGE = (1, 120)
SESSIONS_RANGE = (1, 10)
VOLUME_RANGE = (0, 100)
ALARM_SOUNDS = ("bell", "chime", "digital")


def clamp(value: int, bounds: tuple[int, int]) -> int:
    low, high = bounds
    return max(low, min(high, value))


@dataclass(frozen=True)
class Settings:
    work_min: int = 25
    short_break_min: int = 5
    long_break_min: int = 15
    sessions_before_long_break: int = 4
    auto_start_breaks: bool = False
    auto_start_work: bool = False
    sound_enabled: bool = True
    volume: int = 80
    alarm_sound: str = "bell"

    def clamped(self) -> "Settings":
        return replace(
            self,
            work_min=clamp(self.work_min, MINUTES_RANGE),
            short_break_min=clamp(self.short_break_min, MINUTES_RANGE),
            long_break_min=clamp(self.long_break_min, MINUTES_RANGE),
            sessions_before_long_break=clamp(self.sessions_before_long_break, SESSIONS_RANGE),
            volume=clamp(self.volume, VOLUME_RANGE),
            alarm_sound=self.alarm_sound if self.alarm_sound in ALARM_SOUNDS else ALARM_SOUNDS[0],
        )

    def to_durations(self) -> Durations:
        return Durations(
            work_s=self.work_min * 60,
            short_break_s=self.short_break_min * 60,
            long_break_s=self.long_break_min * 60,
            sessions_before_long_break=self.sessions_before_long_break,
        )
