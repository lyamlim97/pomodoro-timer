from dataclasses import replace

import pytest

from pomodoro.core.phases import Phase
from pomodoro.core.settings import TimerSettings
from pomodoro.services import timer_manager
from pomodoro.services.timer_manager import TimerManager


class FakeClock:
    def __init__(self) -> None:
        self.now = 1000.0

    def __call__(self) -> float:
        return self.now

    def advance(self, seconds: float) -> None:
        self.now += seconds


@pytest.fixture(autouse=True)
def no_debug_seconds(monkeypatch):
    monkeypatch.delenv("POMODORO_DEBUG_SECONDS", raising=False)


@pytest.fixture
def clock():
    return FakeClock()


@pytest.fixture
def manager(qtbot, clock):
    return TimerManager(
        [
            TimerSettings(id="a", name="A", work_min=1),
            TimerSettings(id="b", name="B", work_min=2, auto_start_breaks=True),
        ],
        clock=clock,
    )


def test_timers_use_their_own_settings(manager):
    assert manager.ids() == ["a", "b"]
    assert manager.timer("a").remaining() == 60
    assert manager.timer("b").remaining() == 120


def test_starting_one_timer_pauses_the_others(manager, clock):
    a, b = manager.timer("a"), manager.timer("b")
    a.start()
    clock.advance(10)
    b.start()
    assert b.is_running
    assert not a.is_running
    assert a.remaining() == 50  # A keeps its progress


def test_auto_start_pauses_the_others(manager, clock):
    a, b = manager.timer("a"), manager.timer("b")
    b.start()
    clock.advance(120)
    a.start()  # pauses B before it finishes
    b.start()
    assert not a.is_running
    clock.advance(1)
    b._on_timeout()  # finishes work; B auto-starts its break
    assert b.phase is Phase.SHORT_BREAK
    assert b.is_running
    assert not a.is_running


def test_phase_finished_carries_timer_id(qtbot, manager, clock):
    manager.timer("a").start()
    clock.advance(60)
    with qtbot.waitSignal(manager.phase_finished) as blocker:
        manager.timer("a")._on_timeout()
    assert blocker.args == ["a", Phase.WORK]


def test_update_keeps_elapsed_time(manager, clock):
    a = manager.timer("a")
    a.start()
    clock.advance(30)
    manager.update(replace(manager.settings("a"), name="Renamed", work_min=5))
    assert manager.settings("a").name == "Renamed"
    assert a.remaining() == 270
    assert a.is_running


def test_add_and_remove(qtbot, manager):
    with qtbot.waitSignal(manager.timers_changed):
        manager.add(TimerSettings(id="c"))
    assert manager.ids() == ["a", "b", "c"]
    with qtbot.waitSignal(manager.timers_changed):
        assert manager.remove("b")
    assert manager.ids() == ["a", "c"]


def test_add_rejects_duplicate_id(manager):
    with pytest.raises(ValueError):
        manager.add(TimerSettings(id="a"))


def test_every_timer_can_be_removed_and_added_again(manager):
    assert manager.remove("a")
    assert manager.remove("b")
    assert manager.ids() == []
    assert not manager.remove("b")  # unknown id
    manager.add(TimerSettings(id="c"))
    assert manager.ids() == ["c"]


def test_starts_with_no_timers(qtbot):
    assert TimerManager().ids() == []


def test_removed_timer_is_stopped(manager):
    manager.timer("a").start()
    timer = manager.timer("a")
    manager.remove("a")
    assert not timer.is_running


def test_debug_seconds_override(qtbot, monkeypatch):
    monkeypatch.setattr(timer_manager.os, "environ", {"POMODORO_DEBUG_SECONDS": "5"})
    manager = TimerManager([TimerSettings(id="a")])
    assert manager.timer("a").remaining() == 5


def test_groups_are_unique_and_sorted(qtbot):
    manager = TimerManager(
        [
            TimerSettings(id="a", group="work"),
            TimerSettings(id="b", group="Study"),
            TimerSettings(id="c"),
            TimerSettings(id="d", group="work"),
        ]
    )
    assert manager.groups() == ["Study", "work"]


def test_set_group(qtbot, manager):
    manager.set_group("a", "  Work ")
    assert manager.settings("a").group == "Work"
    manager.set_group("a", None)
    assert manager.settings("a").group is None


def test_rename_and_ungroup(qtbot):
    manager = TimerManager(
        [
            TimerSettings(id="a", group="Work"),
            TimerSettings(id="b", group="Work"),
            TimerSettings(id="c", group="Study"),
        ]
    )
    manager.rename_group("Work", "Job")
    assert manager.groups() == ["Job", "Study"]
    manager.rename_group("Job", "Study")  # merge
    assert manager.groups() == ["Study"]
    manager.rename_group("Study", None)
    assert manager.groups() == []
