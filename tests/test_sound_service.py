import wave

import pytest

from pomodoro.core.settings import ALARM_SOUNDS, SoundSettings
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


def test_play_alarm_uses_given_sound_and_configured_volume(sound, played):
    sound.configure(SoundSettings(enabled=True, volume=40))
    sound.play_alarm("chime")
    effect = sound._alarm
    assert played == [effect]
    assert effect.source().toLocalFile().endswith("chime.wav")
    assert effect.volume() == pytest.approx(0.4 * sound_service.MASTER_GAIN)


def test_each_alarm_plays_its_own_sound(sound, played):
    sound.play_alarm("digital")
    assert sound._alarm.source().toLocalFile().endswith("digital.wav")
    sound.play_alarm("bell")
    assert sound._alarm.source().toLocalFile().endswith("bell.wav")


def test_no_alarm_when_disabled(sound, played):
    sound.configure(SoundSettings(enabled=False, volume=80))
    sound.play_alarm("bell")
    assert played == []


def test_preview_plays_even_when_disabled(sound, played):
    sound.configure(SoundSettings(enabled=False, volume=80))
    sound.preview("digital", 30)
    assert played == [sound._preview]
    assert sound._preview.source().toLocalFile().endswith("digital.wav")
    sound.play_alarm("bell")  # the preview did not turn the alarm on
    assert played == [sound._preview]
