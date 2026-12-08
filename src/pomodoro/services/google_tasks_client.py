import json
from collections.abc import Callable
from datetime import UTC, datetime
from pathlib import Path
from typing import Any

from google.auth.transport.requests import Request
from google.oauth2.credentials import Credentials
from google_auth_oauthlib.flow import InstalledAppFlow
from googleapiclient.discovery import build

from pomodoro.core.google_merge import RemoteList, RemoteTask, SyncResult
from pomodoro.paths import RESOURCES_DIR

SCOPES = ["https://www.googleapis.com/auth/tasks"]
CLIENT_SECRET_PATH = RESOURCES_DIR / "google_client_secret.json"
TOKEN_FILE = "google_token.json"


def _client_secret_config() -> dict | None:
    if not CLIENT_SECRET_PATH.is_file():
        return None
    return json.loads(CLIENT_SECRET_PATH.read_text(encoding="utf-8"))


class GoogleTasksClient:
    """Blocking access to the Google Tasks API. Call it off the UI thread."""

    def __init__(self, token_path: Path) -> None:
        self._token_path = token_path
        self._credentials: Credentials | None = None

    def has_client_secret(self) -> bool:
        return _client_secret_config() is not None

    def is_signed_in(self) -> bool:
        return self._token_path.is_file()

    def sign_in(self) -> None:
        """Opens the browser for consent and stores the resulting token."""
        config = _client_secret_config()
        if config is None:
            raise RuntimeError("Google sign-in is not configured: the client secret is missing.")
        flow = InstalledAppFlow.from_client_config(config, SCOPES)
        self._store(flow.run_local_server(port=0, open_browser=True, timeout_seconds=300))

    def sign_out(self) -> None:
        self._credentials = None
        self._token_path.unlink(missing_ok=True)

    def fetch(self, completed_since: datetime | None = None) -> SyncResult:
        """Every list and open task, plus the tasks completed since `completed_since` if given."""
        service = self._service()
        lists: list[RemoteList] = []
        tasks: list[RemoteTask] = []
        completed: list[RemoteTask] = []
        for task_list in _paged(service.tasklists().list, maxResults=100):
            remote_list = RemoteList(task_list["id"], task_list.get("title", ""))
            lists.append(remote_list)
            for item in _paged(
                service.tasks().list,
                tasklist=remote_list.list_id,
                showCompleted=False,
                showHidden=False,
                maxResults=100,
            ):
                if item.get("title", "").strip():  # Google keeps blank placeholder tasks
                    tasks.append(_remote_task(item, remote_list))
            if completed_since is None:
                continue
            for item in _paged(
                service.tasks().list,
                tasklist=remote_list.list_id,
                showCompleted=True,
                showHidden=True,  # completed tasks cleared in Google's own apps are hidden
                completedMin=completed_since.astimezone(UTC).isoformat(timespec="seconds"),
                maxResults=100,
            ):
                if item.get("status") == "completed" and item.get("title", "").strip():
                    completed.append(_remote_task(item, remote_list))
        return SyncResult(tuple(lists), tuple(tasks), tuple(completed))

    def complete(self, list_id: str, task_id: str) -> None:
        self._service().tasks().patch(
            tasklist=list_id, task=task_id, body={"status": "completed"}
        ).execute()

    def delete(self, list_id: str, task_id: str) -> None:
        self._service().tasks().delete(tasklist=list_id, task=task_id).execute()

    def reopen(self, task_list: RemoteList, task_id: str) -> RemoteTask:
        """Mark a completed task as not done again."""
        item = (
            self._service()
            .tasks()
            .patch(
                tasklist=task_list.list_id,
                task=task_id,
                body={"status": "needsAction", "completed": None, "hidden": False},
            )
            .execute()
        )
        return _remote_task(item, task_list)

    def create(self, task_list: RemoteList, title: str, due: str | None) -> RemoteTask:
        body: dict[str, str] = {"title": title}
        if due:
            body["due"] = _due_to_rfc3339(due)
        item = self._service().tasks().insert(tasklist=task_list.list_id, body=body).execute()
        return _remote_task(item, task_list)

    def update(
        self,
        list_id: str,
        task_id: str,
        title: str,
        due: str | None,
        new_list: RemoteList,
    ) -> RemoteTask:
        """Set the title and due date (None clears it), then move the task if its list changed."""
        tasks = self._service().tasks()
        body = {"title": title, "due": _due_to_rfc3339(due) if due else None}
        item = tasks.patch(tasklist=list_id, task=task_id, body=body).execute()
        if new_list.list_id != list_id:
            item = tasks.move(
                tasklist=list_id, task=task_id, destinationTasklist=new_list.list_id
            ).execute()
        return _remote_task(item, new_list)

    def _service(self) -> Any:  # googleapiclient builds the Resource's methods at runtime
        return build("tasks", "v1", credentials=self._valid_credentials(), cache_discovery=False)

    def _valid_credentials(self) -> Credentials:
        credentials = self._credentials
        if credentials is None:
            if not self._token_path.is_file():
                raise RuntimeError("Not signed in to Google.")
            credentials = Credentials.from_authorized_user_file(str(self._token_path), SCOPES)
        if not credentials.valid:
            if not (credentials.expired and credentials.refresh_token):
                raise RuntimeError("Google sign-in expired. Sign in again from Settings.")
            credentials.refresh(Request())
            self._store(credentials)
        self._credentials = credentials
        return credentials

    def _store(self, credentials: Credentials) -> None:
        self._credentials = credentials
        self._token_path.parent.mkdir(parents=True, exist_ok=True)
        self._token_path.write_text(credentials.to_json(), encoding="utf-8")


def _remote_task(item: dict, task_list: RemoteList) -> RemoteTask:
    return RemoteTask(
        task_id=item["id"],
        list_id=task_list.list_id,
        list_title=task_list.title,
        title=item.get("title", ""),
        due=(item.get("due") or "")[:10] or None,  # RFC 3339; Google keeps only the date
    )


def _due_to_rfc3339(due: str) -> str:
    return f"{due}T00:00:00.000Z"


def _paged(method: Callable[..., Any], **kwargs: Any) -> list[dict]:
    items: list[dict] = []
    page_token = None
    while True:
        response = method(pageToken=page_token, **kwargs).execute()
        items.extend(response.get("items", []))
        page_token = response.get("nextPageToken")
        if not page_token:
            return items
