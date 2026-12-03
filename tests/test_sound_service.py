import wave

import pytest

from pomodoro.core.settings import ALARM_SOUNDS
from pomodoro.services import sound_service
from pomodoro.services.sound_service import SoundService, alarm_path


@pytest.mark.parametrize("name", ALARM_SOUNDS)
def test_bundled_alarm_files_are_valid_wavs(name):
    with wave.open(str(alarm_path(name))) as wav:
        assert wav.getnframes() > 0


@pytest.fixture
def played(monkeypatch):
    calls = []
    monkeypatch.setattr(sound_service, "_restart", lambda effect: calls.append(effect))
    return calls


@pytest.fixture
def sound(qtbot):
    return SoundService()


def test_configure_sets_source_and_volume(sound):
    sound.configure(enabled=True, volume=40, alarm="chime")
    effect = sound._alarm
    assert effect.source().toLocalFile().endswith("chime.wav")
    assert effect.volume() == pytest.approx(0.4 * sound_service.MASTER_GAIN)


def test_play_alarm_when_enabled(sound, played):
    sound.configure(enabled=True, volume=80, alarm="bell")
    sound.play_alarm()
    assert played == [sound._alarm]


def test_no_alarm_when_disabled(sound, played):
    sound.configure(enabled=False, volume=80, alarm="bell")
    sound.play_alarm()
    assert played == []


def test_preview_plays_even_when_disabled_and_keeps_alarm_config(sound, played):
    sound.configure(enabled=False, volume=80, alarm="bell")
    sound.preview("digital", 30)
    assert played == [sound._preview]
    assert sound._alarm.source().toLocalFile().endswith("bell.wav")
    assert not sound.enabled
