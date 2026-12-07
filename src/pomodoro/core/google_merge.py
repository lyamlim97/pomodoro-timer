from collections.abc import Iterable, Mapping
from dataclasses import dataclass, replace

from pomodoro.core.settings import TimerSettings, new_timer_id

# A timer's own settings: what Google doesn't know about, and what a task's timer keeps
# after it is removed (completed, closed elsewhere, signed out) so it can come back with them.
OWN_FIELDS = (
    "work_min",
    "short_break_min",
    "long_break_min",
    "sessions_before_long_break",
    "auto_start_breaks",
    "auto_start_work",
    "alarm_sound",
)
MAX_REMEMBERED = 500

# Google task ID -> TimerSettings(id=task ID) carrying only that task's own settings.
TaskMemory = Mapping[str, TimerSettings]


@dataclass(frozen=True)
class RemoteTask:
    """A task as Google Tasks reports it."""

    task_id: str
    list_id: str
    list_title: str
    title: str
    due: str | None = None  # ISO date (YYYY-MM-DD)


@dataclass(frozen=True)
class RemoteList:
    list_id: str
    title: str


@dataclass(frozen=True)
class SyncResult:
    """Everything one fetch returns: every list (empty ones too), every open task and, when
    asked for, recently completed tasks."""

    lists: tuple[RemoteList, ...] = ()
    tasks: tuple[RemoteTask, ...] = ()
    completed: tuple[RemoteTask, ...] = ()


@dataclass(frozen=True)
class MergeResult:
    added: tuple[TimerSettings, ...] = ()
    updated: tuple[TimerSettings, ...] = ()
    removed_ids: tuple[str, ...] = ()


def timer_from_task(task: RemoteTask, base: TimerSettings | None = None) -> TimerSettings:
    """The timer for `task`: Google's title, list and due date over `base`'s own settings."""
    if base is None:
        base = TimerSettings()
    return replace(
        base,
        name=task.title,
        group=None,
        google_task_id=task.task_id,
        google_list_id=task.list_id,
        google_list_title=task.list_title,
        due=task.due,
    ).clamped()


def _own_settings(timer: TimerSettings, task_id: str) -> TimerSettings:
    return TimerSettings(id=task_id, **{name: getattr(timer, name) for name in OWN_FIELDS})


def remember(memory: TaskMemory, timers: Iterable[TimerSettings]) -> dict[str, TimerSettings]:
    """`memory` with the own settings of every Google timer in `timers`.

    Tasks not in `timers` are kept: their timer may only be gone for now. Settings equal to the
    defaults are not stored, and only the MAX_REMEMBERED most recently remembered tasks are.
    """
    result = dict(memory)
    for timer in timers:
        if timer.google_task_id is None:
            continue
        task_id = timer.google_task_id
        result.pop(task_id, None)  # re-insert at the end: most recently remembered
        own = _own_settings(timer, task_id)
        if own != TimerSettings(id=task_id):
            result[task_id] = own
    for task_id in list(result)[: max(0, len(result) - MAX_REMEMBERED)]:
        del result[task_id]
    return result


def forget(memory: TaskMemory, task_id: str) -> dict[str, TimerSettings]:
    return {key: value for key, value in memory.items() if key != task_id}


def restore_base(memory: TaskMemory, task_id: str) -> TimerSettings | None:
    """The remembered settings for `task_id`, under a fresh timer id, or None."""
    own = memory.get(task_id)
    return None if own is None else replace(own, id=new_timer_id())


def merge(
    existing: Iterable[TimerSettings],
    remote: Iterable[RemoteTask],
    memory: TaskMemory | None = None,
) -> MergeResult:
    """Bring the Google timers in line with `remote`, keeping each timer's own durations and alarm.

    Local timers are never touched. Google timers whose task is gone (completed or deleted
    elsewhere) are removed. A task that gets a timer again takes its own settings from `memory`.
    """
    memory = memory or {}
    by_task = {s.google_task_id: s for s in existing if s.is_google}
    added: list[TimerSettings] = []
    updated: list[TimerSettings] = []
    seen: set[str] = set()

    for task in remote:
        if task.task_id in seen:
            continue
        seen.add(task.task_id)
        current = by_task.get(task.task_id)
        base = current if current is not None else restore_base(memory, task.task_id)
        merged = timer_from_task(task, base)
        if current is None:
            added.append(merged)
        elif merged != current:
            updated.append(merged)

    removed = tuple(s.id for task_id, s in by_task.items() if task_id not in seen)
    return MergeResult(tuple(added), tuple(updated), removed)
