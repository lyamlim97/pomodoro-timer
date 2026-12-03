from collections.abc import Iterable
from dataclasses import dataclass, replace

from pomodoro.core.settings import TimerSettings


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


def merge(existing: Iterable[TimerSettings], remote: Iterable[RemoteTask]) -> MergeResult:
    """Bring the Google timers in line with `remote`, keeping each timer's own durations and alarm.

    Local timers are never touched. Google timers whose task is gone (completed or deleted
    elsewhere) are removed.
    """
    by_task = {s.google_task_id: s for s in existing if s.is_google}
    added: list[TimerSettings] = []
    updated: list[TimerSettings] = []
    seen: set[str] = set()

    for task in remote:
        if task.task_id in seen:
            continue
        seen.add(task.task_id)
        current = by_task.get(task.task_id)
        merged = timer_from_task(task, current)
        if current is None:
            added.append(merged)
        elif merged != current:
            updated.append(merged)

    removed = tuple(s.id for task_id, s in by_task.items() if task_id not in seen)
    return MergeResult(tuple(added), tuple(updated), removed)
