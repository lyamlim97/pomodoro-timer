"""Synthesize the bundled alarm WAVs. Run: uv run python scripts/generate_sounds.py"""

import math
import struct
import wave
from collections.abc import Callable, Iterable
from pathlib import Path

SAMPLE_RATE = 44100
OUT_DIR = Path(__file__).resolve().parent.parent / "src" / "pomodoro" / "resources" / "sounds"

Note = tuple[float, float, float]  # (start_s, frequency_hz, length_s)


def _render(
    notes: Iterable[Note],
    total_s: float,
    voice: Callable[[float, float, float], float],
) -> list[float]:
    samples = [0.0] * int(total_s * SAMPLE_RATE)
    for start, freq, length in notes:
        offset = int(start * SAMPLE_RATE)
        for i in range(int(length * SAMPLE_RATE)):
            if offset + i < len(samples):
                samples[offset + i] += voice(i / SAMPLE_RATE, freq, length)
    return samples


def _bell_voice(t: float, freq: float, _length: float) -> float:
    partials = ((1.0, 1.0), (2.0, 0.5), (2.76, 0.3), (5.4, 0.15))
    tone = sum(amp * math.sin(2 * math.pi * freq * ratio * t) for ratio, amp in partials)
    return tone * math.exp(-3.0 * t)


def _chime_voice(t: float, freq: float, _length: float) -> float:
    attack = min(1.0, t / 0.01)
    tone = math.sin(2 * math.pi * freq * t) + 0.3 * math.sin(2 * math.pi * freq * 3 * t)
    return attack * tone * math.exp(-4.0 * t)


def _digital_voice(t: float, freq: float, length: float) -> float:
    edge = min(1.0, t / 0.005, (length - t) / 0.005)
    return edge * (1.0 if math.sin(2 * math.pi * freq * t) >= 0 else -1.0) * 0.5


def _write(name: str, samples: list[float]) -> None:
    peak = max(abs(s) for s in samples) or 1.0
    scale = 0.8 * 32767 / peak
    frames = b"".join(struct.pack("<h", int(s * scale)) for s in samples)
    OUT_DIR.mkdir(parents=True, exist_ok=True)
    with wave.open(str(OUT_DIR / f"{name}.wav"), "wb") as wav:
        wav.setnchannels(1)
        wav.setsampwidth(2)
        wav.setframerate(SAMPLE_RATE)
        wav.writeframes(frames)


def main() -> None:
    _write("bell", _render([(0.0, 880, 1.5), (0.6, 880, 1.5)], 2.2, _bell_voice))
    chime = [(0.0, 1046.5, 1.2), (0.18, 1318.5, 1.2), (0.36, 1568.0, 1.4)]
    _write("chime", _render(chime, 1.9, _chime_voice))
    beeps = [(start, 1000, 0.12) for burst in (0.0, 0.6) for start in (burst, burst + 0.2)]
    _write("digital", _render(beeps, 1.0, _digital_voice))
    print(f"Wrote sounds to {OUT_DIR}")


if __name__ == "__main__":
    main()
