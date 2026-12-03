from collections.abc import Callable
from datetime import datetime, timedelta
from typing import Any, Protocol

from PySide6.QtCore import QObject, QRunnable, QThreadPool, QTimer, Signal

from pomodoro.core.google_merge import RemoteList, RemoteTask, SyncResult

COMPLETED_DAYS = 7  # how far back completed tasks are shown


class TasksClient(Protocol):
    def has_client_secret(self) -> bool: ...
    def is_signed_in(self) -> bool: ...
    def sign_in(self) -> None: ...
    def sign_out(self) -> None: ...
    def fetch(self, completed_since: datetime | None = None) -> SyncResult: ...
    def complete(self, list_id: str, task_id: str) -> None: ...
    def reopen(self, task_list: RemoteList, task_id: str) -> RemoteTask: ...
    def delete(self, list_id: str, task_id: str) -> None: ...
    def create(self, task_list: RemoteList, title: str, due: str | None) -> RemoteTask: ...
    def update(
        self, list_id: str, task_id: str, title: str, due: str | None, new_list: RemoteList
    ) -> RemoteTask: ...


class _JobSignals(QObject):
    done = Signal(int, object)  # job id, result
    error = Signal(int, str)  # job id, message


class _Job(QRunnable):
    def __init__(self, job_id: int, work: Callable[[], Any], signals: _JobSignals) -> None:
        super().__init__()
        self._job_id = job_id
        self._work = work
        self._signals = signals

    def run(self) -> None:
        try:
            result = self._work()
        except Exception as error:  # report every failure to the UI instead of losing it
            self._signals.error.emit(self._job_id, str(error) or type(error).__name__)
        else:
            self._signals.done.emit(self._job_id, result)


class GoogleSync(QObject):
    """Runs Google Tasks calls on a worker thread and re-syncs on an interval."""

    synced = Signal(object)  # SyncResult
    completed = Signal(str)  # timer id
    deleted = Signal(str)  # timer id
    task_created = Signal(object)  # RemoteTask
    task_updated = Signal(str, object)  # timer id, RemoteTask
    task_reopened = Signal(object)  # RemoteTask, open again
    failed = Signal(str)  # message: sign-in, or changing a task, failed
    sync_failed = Signal(str)  # message: fetching tasks failed (often just offline)
    signed_in_changed = Signal(bool)
    syncing_changed = Signal(bool)  # a fetch started (True) or finished (False)

    def __init__(
        self,
        client: TasksClient,
        interval_min: int = 0,
        show_completed: bool = False,
        pool: QThreadPool | None = None,
        parent: QObject | None = None,
    ) -> None:
        super().__init__(parent)
        self._client = client
        self._pool = pool or QThreadPool.globalInstance()
        self._signals = _JobSignals(self)
        self._signals.done.connect(self._on_job_done)
        self._signals.error.connect(self._on_job_error)
        self._handlers: dict[int, tuple[Callable[[Any], None], Callable[[str], None]]] = {}
        self._next_job_id = 0
        self._fetching = False
        self._signing_in = False
        self._lists: tuple[RemoteList, ...] = ()
        self._show_completed = show_completed
        self._refetch = False
        self._timer = QTimer(self)
        self._timer.timeout.connect(self.refresh)
        self.set_interval(interval_min)

    def is_available(self) -> bool:
        return self._client.has_client_secret()

    def is_signed_in(self) -> bool:
        return self._client.is_signed_in()

    @property
    def lists(self) -> tuple[RemoteList, ...]:
        """Every Google list, as of the last successful sync."""
        return self._lists

    @property
    def show_completed(self) -> bool:
        return self._show_completed

    def set_show_completed(self, show: bool) -> None:
        """Also fetch tasks completed in the last COMPLETED_DAYS days, so they can be reopened."""
        if show != self._show_completed:
            self._show_completed = show
            self._refetch = self._fetching  # a fetch under way still uses the old choice
            self.refresh()

    @property
    def interval_ms(self) -> int:
        return self._timer.interval() if self._timer.isActive() else 0

    def set_interval(self, minutes: int) -> None:
        if minutes > 0:
            self._timer.start(minutes * 60_000)
        else:
            self._timer.stop()

    def refresh(self) -> None:
        if self._fetching or not self._client.is_signed_in():
            return
        self._fetching = True
        self.syncing_changed.emit(True)
        since = datetime.now().astimezone() - timedelta(days=COMPLETED_DAYS)
        completed_since = since if self._show_completed else None
        self._run(
            lambda: self._client.fetch(completed_since), self._on_fetched, self._on_fetch_failed
        )

    def complete(self, timer_id: str, list_id: str, task_id: str) -> None:
        self._run(
            lambda: self._client.complete(list_id, task_id),
            lambda _result: self.completed.emit(timer_id),
            self.failed.emit,
        )

    def delete_task(self, timer_id: str, list_id: str, task_id: str) -> None:
        self._run(
            lambda: self._client.delete(list_id, task_id),
            lambda _result: self.deleted.emit(timer_id),
            self.failed.emit,
        )

    def reopen_task(self, task: RemoteTask) -> None:
        task_list = RemoteList(task.list_id, task.list_title)
        self._run(
            lambda: self._client.reopen(task_list, task.task_id),
            self.task_reopened.emit,
            self.failed.emit,
        )

    def create_task(self, task_list: RemoteList, title: str, due: str | None) -> None:
        self._run(
            lambda: self._client.create(task_list, title, due),
            self.task_created.emit,
            self.failed.emit,
        )

    def update_task(
        self,
        timer_id: str,
        list_id: str,
        task_id: str,
        title: str,
        due: str | None,
        new_list: RemoteList,
    ) -> None:
        self._run(
            lambda: self._client.update(list_id, task_id, title, due, new_list),
            lambda task: self.task_updated.emit(timer_id, task),
            self.failed.emit,
        )

    def sign_in(self) -> None:
        if self._signing_in:
            return
        self._signing_in = True
        self._run(self._client.sign_in, self._on_signed_in, self._on_sign_in_failed)

    def sign_out(self) -> None:
        self._client.sign_out()
        self._lists = ()
        self.signed_in_changed.emit(False)

    def _on_fetched(self, result: SyncResult) -> None:
        self._fetching = False
        self.syncing_changed.emit(False)
        if self._client.is_signed_in():  # drop results that arrive after signing out
            self._lists = result.lists
            self.synced.emit(result)
        self._refetch_if_asked()

    def _on_fetch_failed(self, message: str) -> None:
        self._fetching = False
        self.syncing_changed.emit(False)
        self.sync_failed.emit(message)
        self._refetch_if_asked()

    def _refetch_if_asked(self) -> None:
        if self._refetch:
            self._refetch = False
            self.refresh()

    def _on_signed_in(self, _result: object) -> None:
        self._signing_in = False
        self.signed_in_changed.emit(True)
        self.refresh()

    def _on_sign_in_failed(self, message: str) -> None:
        self._signing_in = False
        self.failed.emit(message)

    def _run(
        self,
        work: Callable[[], Any],
        on_done: Callable[[Any], None],
        on_error: Callable[[str], None],
    ) -> None:
        job_id = self._next_job_id
        self._next_job_id += 1
        self._handlers[job_id] = (on_done, on_error)
        self._pool.start(_Job(job_id, work, self._signals))

    def _on_job_done(self, job_id: int, result: object) -> None:
        on_done, _ = self._handlers.pop(job_id)
        on_done(result)

    def _on_job_error(self, job_id: int, message: str) -> None:
        _, on_error = self._handlers.pop(job_id)
        on_error(message)
