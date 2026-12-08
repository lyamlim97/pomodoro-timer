from pomodoro.core.google_merge import RemoteList, RemoteTask, SyncResult

INBOX = RemoteList("L1", "Inbox")
WORK = RemoteList("L2", "Work")


class FakeClock:
    def __init__(self) -> None:
        self.now = 1000.0

    def __call__(self) -> float:
        return self.now

    def advance(self, seconds: float) -> None:
        self.now += seconds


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
