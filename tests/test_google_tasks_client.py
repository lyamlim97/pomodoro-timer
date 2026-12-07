from datetime import UTC, datetime

import pytest

from pomodoro.core.google_merge import RemoteList, RemoteTask, SyncResult
from pomodoro.services.google_tasks_client import GoogleTasksClient


class _Request:
    def __init__(self, response):
        self._response = response

    def execute(self):
        return self._response


class FakeService:
    """Records Google Tasks API calls and answers them like Google would."""

    def __init__(self, lists=(), tasks_by_list=None, done_by_list=None):
        self.calls: list[tuple[str, dict]] = []
        self._lists = list(lists)
        self._tasks_by_list = tasks_by_list or {}
        self._done_by_list = done_by_list or {}

    def tasklists(self):
        return self

    def tasks(self):
        return self

    def list(self, **kwargs):
        if kwargs.get("showCompleted"):
            self.calls.append(("list completed", kwargs))
            return _Request({"items": self._done_by_list.get(kwargs["tasklist"], [])})
        if "tasklist" in kwargs:
            return _Request({"items": self._tasks_by_list.get(kwargs["tasklist"], [])})
        return _Request({"items": self._lists})

    def insert(self, **kwargs):
        self.calls.append(("insert", kwargs))
        return _Request({"id": "new", **kwargs["body"]})

    def patch(self, **kwargs):
        self.calls.append(("patch", kwargs))
        return _Request({"id": kwargs["task"], **kwargs["body"]})

    def delete(self, **kwargs):
        self.calls.append(("delete", kwargs))
        return _Request("")

    def move(self, **kwargs):
        self.calls.append(("move", kwargs))
        return _Request({"id": "moved", "title": "Moved title", "due": None})


@pytest.fixture
def client_with(monkeypatch, tmp_path):
    def make(service):
        client = GoogleTasksClient(tmp_path / "token.json")
        monkeypatch.setattr(client, "_service", lambda: service)
        return client

    return make


WORK = RemoteList("L2", "Work")


def test_fetch_includes_empty_lists_and_skips_blank_tasks(client_with):
    service = FakeService(
        lists=[{"id": "L1", "title": "Inbox"}, {"id": "L2", "title": "Work"}],
        tasks_by_list={
            "L1": [
                {"id": "t1", "title": "Milk", "due": "2026-12-05T00:00:00.000Z"},
                {"id": "blank", "title": "  "},
            ]
        },
    )
    assert client_with(service).fetch() == SyncResult(
        (RemoteList("L1", "Inbox"), WORK),
        (RemoteTask("t1", "L1", "Inbox", "Milk", "2026-12-05"),),
    )


def test_create_sends_title_and_due(client_with):
    service = FakeService()
    task = client_with(service).create(WORK, "Plan", "2026-12-10")
    assert service.calls == [
        ("insert", {"tasklist": "L2", "body": {"title": "Plan", "due": "2026-12-10T00:00:00.000Z"}})
    ]
    assert task == RemoteTask("new", "L2", "Work", "Plan", "2026-12-10")


def test_create_without_due(client_with):
    service = FakeService()
    client_with(service).create(WORK, "Plan", None)
    assert service.calls[0][1]["body"] == {"title": "Plan"}


def test_update_in_same_list_only_patches(client_with):
    service = FakeService()
    task = client_with(service).update("L2", "t1", "Renamed", None, WORK)
    assert service.calls == [
        ("patch", {"tasklist": "L2", "task": "t1", "body": {"title": "Renamed", "due": None}})
    ]
    assert task == RemoteTask("t1", "L2", "Work", "Renamed", None)


def test_update_to_another_list_patches_then_moves(client_with):
    service = FakeService()
    task = client_with(service).update("L1", "t1", "Renamed", "2026-12-24", WORK)
    assert [name for name, _ in service.calls] == ["patch", "move"]
    assert service.calls[0][1]["body"] == {"title": "Renamed", "due": "2026-12-24T00:00:00.000Z"}
    assert service.calls[1][1] == {"tasklist": "L1", "task": "t1", "destinationTasklist": "L2"}
    assert task == RemoteTask("moved", "L2", "Work", "Moved title", None)


def test_fetch_completed_since(client_with):
    service = FakeService(
        lists=[{"id": "L2", "title": "Work"}],
        tasks_by_list={"L2": [{"id": "t1", "title": "Open"}]},
        done_by_list={
            "L2": [
                {"id": "t2", "title": "Shipped", "status": "completed"},
                {"id": "t3", "title": "Still open", "status": "needsAction"},
            ]
        },
    )
    since = datetime(2026, 11, 26, 9, 30, tzinfo=UTC)
    result = client_with(service).fetch(completed_since=since)
    assert result.tasks == (RemoteTask("t1", "L2", "Work", "Open"),)
    assert result.completed == (RemoteTask("t2", "L2", "Work", "Shipped"),)
    _, kwargs = service.calls[0]
    assert (kwargs["showHidden"], kwargs["completedMin"]) == (True, "2026-11-26T09:30:00+00:00")


def test_fetch_skips_completed_unless_asked(client_with):
    service = FakeService(lists=[{"id": "L2", "title": "Work"}])
    assert client_with(service).fetch().completed == ()
    assert service.calls == []


def test_reopen_marks_task_not_done(client_with):
    service = FakeService()
    task = client_with(service).reopen(WORK, "t2")
    assert service.calls == [
        (
            "patch",
            {
                "tasklist": "L2",
                "task": "t2",
                "body": {"status": "needsAction", "completed": None, "hidden": False},
            },
        )
    ]
    assert task == RemoteTask("t2", "L2", "Work", "")


def test_delete(client_with):
    service = FakeService()
    client_with(service).delete("L2", "t1")
    assert service.calls == [("delete", {"tasklist": "L2", "task": "t1"})]
