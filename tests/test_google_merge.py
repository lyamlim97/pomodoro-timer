from pomodoro.core import google_merge
from pomodoro.core.google_merge import (
    MergeResult,
    RemoteTask,
    forget,
    merge,
    remember,
    restore_base,
    timer_from_task,
)
from pomodoro.core.settings import TimerSettings


def _task(task_id="t1", list_id="L1", list_title="Inbox", title="Write report", due=None):
    return RemoteTask(task_id, list_id, list_title, title, due)


def test_new_task_becomes_timer_with_default_durations():
    result = merge([], [_task(due="2026-12-05")])
    assert result.updated == () and result.removed_ids == ()
    (added,) = result.added
    assert added.name == "Write report"
    assert added.google_task_id == "t1"
    assert added.google_list_id == "L1"
    assert added.google_list_title == "Inbox"
    assert added.due == "2026-12-05"
    assert added.group is None
    assert added.work_min == TimerSettings().work_min


def test_update_keeps_custom_settings_and_takes_google_fields():
    existing = TimerSettings(
        id="x",
        name="Old",
        google_task_id="t1",
        google_list_id="L1",
        work_min=50,
        alarm_sound="chime",
    )
    result = merge(
        [existing], [_task(list_id="L2", list_title="Work", title="New", due="2027-01-02")]
    )
    (updated,) = result.updated
    assert updated.id == "x"
    assert (updated.work_min, updated.alarm_sound) == (50, "chime")
    assert (updated.name, updated.google_list_id, updated.google_list_title, updated.due) == (
        "New",
        "L2",
        "Work",
        "2027-01-02",
    )


def test_unchanged_task_is_not_reported():
    existing = merge([], [_task()]).added
    assert merge(existing, [_task()]) == MergeResult()


def test_vanished_task_is_removed_and_local_timers_untouched():
    local = TimerSettings(id="local", name="Focus")
    google = TimerSettings(id="g", name="Done elsewhere", google_task_id="gone")
    result = merge([local, google], [])
    assert result.removed_ids == ("g",)
    assert result.added == () and result.updated == ()


def test_duplicate_remote_tasks_are_added_once():
    assert len(merge([], [_task(), _task()]).added) == 1


def test_timer_from_task_keeps_base_settings():
    base = TimerSettings(id="x", name="Old", work_min=50, alarm_sound="chime", group="Work")
    timer = timer_from_task(_task(title="New", due="2026-12-05"), base)
    assert (timer.id, timer.work_min, timer.alarm_sound) == ("x", 50, "chime")
    assert (timer.name, timer.group, timer.google_task_id, timer.due) == (
        "New",
        None,
        "t1",
        "2026-12-05",
    )


def test_timer_from_task_without_base_gets_fresh_id_and_defaults():
    first, second = timer_from_task(_task()), timer_from_task(_task())
    assert first.id != second.id
    assert first.work_min == TimerSettings().work_min


def _custom_google_timer(task_id="t1", timer_id="x"):
    return TimerSettings(
        id=timer_id,
        name="Write report",
        google_task_id=task_id,
        google_list_id="L1",
        work_min=40,
        short_break_min=10,
        long_break_min=20,
        auto_start_breaks=True,
        alarm_sound="chime",
    )


def test_remember_keeps_own_settings_of_google_timers_only():
    memory = remember({}, [_custom_google_timer(), TimerSettings(id="local", work_min=50)])
    assert list(memory) == ["t1"]
    own = memory["t1"]
    assert own.id == "t1"
    assert (own.work_min, own.short_break_min, own.long_break_min) == (40, 10, 20)
    assert (own.auto_start_breaks, own.alarm_sound) == (True, "chime")
    assert own.name == TimerSettings().name and own.google_task_id is None


def test_remember_keeps_tasks_whose_timer_is_gone():
    memory = remember({}, [_custom_google_timer()])
    assert remember(memory, []) == memory


def test_remember_skips_and_drops_default_settings():
    plain = TimerSettings(id="x", google_task_id="t1")
    assert remember({}, [plain]) == {}
    memory = remember({}, [_custom_google_timer()])
    assert remember(memory, [plain]) == {}  # set back to the defaults: nothing to restore


def test_remember_caps_by_most_recently_remembered(monkeypatch):
    monkeypatch.setattr(google_merge, "MAX_REMEMBERED", 2)
    memory = remember({}, [_custom_google_timer("a"), _custom_google_timer("b")])
    memory = remember(memory, [_custom_google_timer("a")])  # "a" is now the most recent
    memory = remember(memory, [_custom_google_timer("c")])
    assert list(memory) == ["a", "c"]


def test_forget_drops_the_task():
    memory = remember({}, [_custom_google_timer("a"), _custom_google_timer("b")])
    assert list(forget(memory, "a")) == ["b"]
    assert forget(memory, "missing") == memory


def test_restore_base_gives_fresh_id():
    memory = remember({}, [_custom_google_timer()])
    first, second = restore_base(memory, "t1"), restore_base(memory, "t1")
    assert first.id != second.id and "t1" not in (first.id, second.id)
    assert first.work_min == 40
    assert restore_base(memory, "other") is None


def test_returning_task_gets_its_remembered_settings():
    memory = remember({}, [_custom_google_timer()])
    (added,) = merge([], [_task(title="Renamed", list_id="L2", due="2027-01-02")], memory).added
    assert (added.work_min, added.short_break_min, added.long_break_min) == (40, 10, 20)
    assert (added.auto_start_breaks, added.alarm_sound) == (True, "chime")
    assert (added.name, added.google_task_id, added.google_list_id, added.due) == (
        "Renamed",
        "t1",
        "L2",
        "2027-01-02",
    )
    assert added.id != "x"


def test_task_without_memory_gets_defaults():
    memory = remember({}, [_custom_google_timer("other")])
    (added,) = merge([], [_task()], memory).added
    assert added.work_min == TimerSettings().work_min


def test_existing_timer_ignores_memory():
    memory = remember({}, [_custom_google_timer()])
    existing = TimerSettings(
        id="x",
        name="Write report",
        google_task_id="t1",
        google_list_id="L1",
        google_list_title="Inbox",
        work_min=30,
    )
    assert merge([existing], [_task()], memory) == MergeResult()
