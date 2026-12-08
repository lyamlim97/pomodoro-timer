from dataclasses import dataclass
from enum import Enum


class Phase(Enum):
    WORK = "Work"
    SHORT_BREAK = "Short break"
    LONG_BREAK = "Long break"

    @property
    def label(self) -> str:
        return self.value


@dataclass(frozen=True)
class Durations:
    work_s: int = 25 * 60
    short_break_s: int = 5 * 60
    long_break_s: int = 15 * 60
    sessions_before_long_break: int = 4

    def for_phase(self, phase: Phase) -> int:
        match phase:
            case Phase.WORK:
                return self.work_s
            case Phase.SHORT_BREAK:
                return self.short_break_s
            case Phase.LONG_BREAK:
                return self.long_break_s
