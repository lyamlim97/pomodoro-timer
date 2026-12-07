from pomodoro.core.google_merge import MergeResult, RemoteTask, merge, timer_from_task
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
