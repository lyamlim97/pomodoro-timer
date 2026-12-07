from datetime import datetime, timedelta

import pytest

from pomodoro.core.google_merge import RemoteList, RemoteTask, SyncResult
from pomodoro.services.google_sync import GoogleSync

INBOX = RemoteList("L1", "Inbox")
WORK = RemoteList("L2", "Work")


class FakeClient:
    def __init__(self, signed_in=True, tasks=None, error=None, done=None):
        self.signed_in = signed_in
        self.tasks = tasks or []
        self.done = done or []
        self.fetched_since: list = []
        self.error = error
        self.completed: list[tuple[str, str]] = []
        self.calls: list[tuple] = []

    def has_client_secret(self):
        return True

    def is_signed_in(self):
        return self.signed_in

    def sign_in(self):
        if self.error:
            raise RuntimeError(self.error)
        self.signed_in = True

    def sign_out(self):
        self.signed_in = False

    def fetch(self, completed_since=None):
        if self.error:
            raise RuntimeError(self.error)
        self.fetched_since.append(completed_since)
        done = tuple(self.done) if completed_since else ()
        return SyncResult((INBOX, WORK), tuple(self.tasks), done)

    def delete(self, list_id, task_id):
        if self.error:
            raise RuntimeError(self.error)
        self.calls.append(("delete", list_id, task_id))

    def reopen(self, task_list, task_id):
        if self.error:
            raise RuntimeError(self.error)
        self.calls.append(("reopen", task_list, task_id))
        return RemoteTask(task_id, task_list.list_id, task_list.title, "Reopened")

    def complete(self, list_id, task_id):
        if self.error:
            raise RuntimeError(self.error)
        self.completed.append((list_id, task_id))

    def create(self, task_list, title, due):
        if self.error:
            raise RuntimeError(self.error)
        self.calls.append(("create", task_list, title, due))
        return RemoteTask("new", task_list.list_id, task_list.title, title, due)

    def update(self, list_id, task_id, title, due, new_list):
        if self.error:
            raise RuntimeError(self.error)
        self.calls.append(("update", list_id, task_id, title, due, new_list))
        return RemoteTask(task_id, new_list.list_id, new_list.title, title, due)


TASK = RemoteTask("t1", "L1", "Inbox", "Write report")


@pytest.fixture
def make_sync(qtbot):
    def make(client, interval_min=0, show_completed=False):
        return GoogleSync(client, interval_min, show_completed)

    return make


def test_refresh_emits_synced(qtbot, make_sync):
    sync = make_sync(FakeClient(tasks=[TASK]))
    assert sync.lists == ()
    with qtbot.waitSignal(sync.synced) as blocker:
        sync.refresh()
    assert blocker.args == [SyncResult((INBOX, WORK), (TASK,))]
    assert sync.lists == (INBOX, WORK)


def test_create_task(qtbot, make_sync):
    client = FakeClient()
    sync = make_sync(client)
    with qtbot.waitSignal(sync.task_created) as blocker:
        sync.create_task(WORK, "Plan", "2026-12-10")
    assert blocker.args == [RemoteTask("new", "L2", "Work", "Plan", "2026-12-10")]
    assert client.calls == [("create", WORK, "Plan", "2026-12-10")]


def test_update_task(qtbot, make_sync):
    client = FakeClient()
    sync = make_sync(client)
    with qtbot.waitSignal(sync.task_updated) as blocker:
        sync.update_task("timer-1", "L1", "t1", "Renamed", None, WORK)
    assert blocker.args == ["timer-1", RemoteTask("t1", "L2", "Work", "Renamed", None)]
    assert client.calls == [("update", "L1", "t1", "Renamed", None, WORK)]


def test_create_and_update_errors_emit_failed(qtbot, make_sync):
    sync = make_sync(FakeClient(error="quota"))
    with qtbot.waitSignal(sync.failed) as blocker:
        sync.create_task(WORK, "Plan", None)
    assert blocker.args == ["quota"]
    with qtbot.waitSignal(sync.failed):
        sync.update_task("timer-1", "L1", "t1", "x", None, WORK)


def test_sign_out_forgets_lists(qtbot, make_sync):
    sync = make_sync(FakeClient())
    with qtbot.waitSignal(sync.synced):
        sync.refresh()
    sync.sign_out()
    assert sync.lists == ()


def test_syncing_changed_brackets_a_fetch(qtbot, make_sync):
    for client, done_signal in ((FakeClient(), "synced"), (FakeClient(error="x"), "sync_failed")):
        sync = make_sync(client)
        states = []
        sync.syncing_changed.connect(states.append)
        with qtbot.waitSignal(getattr(sync, done_signal)):
            sync.refresh()
        assert states == [True, False]


def test_refresh_does_nothing_when_signed_out(qtbot, make_sync):
    sync = make_sync(FakeClient(signed_in=False))
    with qtbot.assertNotEmitted(sync.synced, wait=100):
        sync.refresh()


def test_fetch_error_emits_sync_failed(qtbot, make_sync):
    sync = make_sync(FakeClient(error="offline"))
    with qtbot.waitSignal(sync.sync_failed) as blocker:
        sync.refresh()
    assert blocker.args == ["offline"]


def test_results_after_sign_out_are_dropped(qtbot, make_sync):
    client = FakeClient(tasks=[TASK])
    sync = make_sync(client)
    with qtbot.assertNotEmitted(sync.synced, wait=200):
        sync.refresh()
        client.signed_in = False


def test_complete_calls_client_and_emits_timer_id(qtbot, make_sync):
    client = FakeClient()
    sync = make_sync(client)
    with qtbot.waitSignal(sync.completed) as blocker:
        sync.complete("timer-1", "L1", "t1")
    assert blocker.args == ["timer-1"]
    assert client.completed == [("L1", "t1")]


def test_complete_error_emits_failed(qtbot, make_sync):
    sync = make_sync(FakeClient(error="nope"))
    with qtbot.waitSignal(sync.failed) as blocker:
        sync.complete("timer-1", "L1", "t1")
    assert blocker.args == ["nope"]


def test_sign_in_then_fetches(qtbot, make_sync):
    sync = make_sync(FakeClient(signed_in=False, tasks=[TASK]))
    with qtbot.waitSignals([sync.signed_in_changed, sync.synced]):
        sync.sign_in()


def test_sign_out_emits_change(qtbot, make_sync):
    client = FakeClient()
    sync = make_sync(client)
    with qtbot.waitSignal(sync.signed_in_changed) as blocker:
        sync.sign_out()
    assert blocker.args == [False]
    assert not client.signed_in


def test_interval(make_sync):
    sync = make_sync(FakeClient(), interval_min=10)
    assert sync.interval_ms == 600_000
    sync.set_interval(0)
    assert sync.interval_ms == 0


DONE = RemoteTask("t9", "L2", "Work", "Shipped")


def test_completed_tasks_fetched_only_when_shown(qtbot, make_sync):
    client = FakeClient(tasks=[TASK], done=[DONE])
    sync = make_sync(client)
    with qtbot.waitSignal(sync.synced) as blocker:
        sync.refresh()
    assert blocker.args[0].completed == ()
    assert client.fetched_since == [None]

    with qtbot.waitSignal(sync.synced) as blocker:
        sync.set_show_completed(True)
    assert blocker.args[0].completed == (DONE,)
    since = client.fetched_since[-1]
    assert timedelta(days=6) < datetime.now().astimezone() - since < timedelta(days=8)


def test_toggling_during_a_fetch_fetches_again(qtbot, make_sync):
    client = FakeClient(done=[DONE])
    sync = make_sync(client)
    results = []
    sync.synced.connect(results.append)
    sync.refresh()
    sync.set_show_completed(True)  # the first fetch is already under way
    qtbot.waitUntil(lambda: len(results) == 2)
    assert [r.completed for r in results] == [(), (DONE,)]


def test_reopen_task(qtbot, make_sync):
    client = FakeClient()
    sync = make_sync(client, show_completed=True)
    assert sync.show_completed
    with qtbot.waitSignal(sync.task_reopened) as blocker:
        sync.reopen_task(DONE)
    assert client.calls == [("reopen", WORK, "t9")]
    assert blocker.args == [RemoteTask("t9", "L2", "Work", "Reopened")]


def test_reopen_error_emits_failed(qtbot, make_sync):
    sync = make_sync(FakeClient(error="nope"))
    with qtbot.waitSignal(sync.failed) as blocker:
        sync.reopen_task(DONE)
    assert blocker.args == ["nope"]


def test_delete_task(qtbot, make_sync):
    client = FakeClient()
    sync = make_sync(client)
    with qtbot.waitSignal(sync.deleted) as blocker:
        sync.delete_task("timer-1", "L1", "t1")
    assert blocker.args == ["timer-1"]
    assert client.calls == [("delete", "L1", "t1")]


def test_delete_error_emits_failed(qtbot, make_sync):
    sync = make_sync(FakeClient(error="nope"))
    with qtbot.assertNotEmitted(sync.deleted), qtbot.waitSignal(sync.failed) as blocker:
        sync.delete_task("timer-1", "L1", "t1")
    assert blocker.args == ["nope"]
