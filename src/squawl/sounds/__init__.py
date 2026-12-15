"""Squawl's little sounds. A set is a folder of WAV files named after what happened:

    wake.wav  question.wav  done.wav  oops.wav  warning.wav  thinking.wav

Pick one with --sounds or SQUAWL_SOUNDS. To add your own, put a folder in ~/.config/squawl/sounds.
Sounds it doesn't have come from the default set. The built-in ones are made by art/sounds.py.
"""

from __future__ import annotations

import os
import sys
import threading
import time
import wave
from pathlib import Path

from .. import config

DEFAULT = "bubbles"
OFF = ("off", "none", "no", "0")
NAMES = ("wake", "question", "done", "oops", "warning", "thinking")
MOODS = {"wake": "wake", "asking": "question", "oops": "oops"}
AGAIN = 8.0  # seconds before another question gets a sound, so it doesn't beep before every click
MUMBLE = 20.0  # seconds of quiet work before it mumbles to itself


def mine() -> Path:
    return config.path().parent / "sounds"


def sets() -> list[str]:
    """Every set there is, yours included."""
    found = {p.name for base in (Path(__file__).parent, mine()) if base.is_dir() for p in base.iterdir() if any(p.glob("*.wav"))}
    return sorted(found, key=lambda s: (s != DEFAULT, s))


def choose(flag: str | None = None) -> str | None:
    """The set to use, or None for no sounds."""
    wanted = (flag or os.environ.get("SQUAWL_SOUNDS") or DEFAULT).strip()
    if wanted.lower() in OFF:
        return None
    if wanted not in sets():
        raise ValueError(f"no sounds called {wanted!r}. There's {', '.join(sets())}, or off.")
    return wanted


def load(title: str) -> dict:
    """{sound: (rate, samples)}"""
    import numpy as np

    out = {}
    for name in NAMES:
        places = [base / t / f"{name}.wav" for t in (title, DEFAULT) for base in (mine(), Path(__file__).parent)]
        file = next((p for p in places if p.is_file()), None)
        if not file:
            continue
        try:
            with wave.open(str(file)) as f:
                if f.getsampwidth() != 2:
                    raise wave.Error("it isn't 16-bit")
                out[name] = f.getframerate(), np.frombuffer(f.readframes(f.getnframes()), "<i2").reshape(-1, f.getnchannels())
        except (wave.Error, EOFError, ValueError) as exc:
            raise ValueError(f"can't use {file}: {exc}. Save it as a 16-bit WAV file.") from None
    return out


def like_speech(rate: int, samples) -> bool:
    """Would the microphone take this for someone talking?"""
    import numpy as np
    from faster_whisper.vad import get_speech_timestamps

    mono = samples.mean(1) / 32768
    at16k = np.interp(np.arange(0, len(mono) / rate, 1 / 16000), np.arange(len(mono)) / rate, mono)
    return bool(get_speech_timestamps(np.pad(at16k, 8000).astype(np.float32)))


class Sounds:
    """A Presence that also makes sounds. Everything else goes to the one it wraps."""

    def __init__(self, presence, title: str, speaks: bool = False) -> None:
        self._presence, self._speaks = presence, speaks
        self._sounds = load(title)
        self._listener, self._muffle = None, set()
        self._lock = threading.Lock()
        self._asked = -AGAIN
        self._last = time.monotonic()  # when it last made a sound, or started working
        self._until = 0.0

    def __getattr__(self, name: str):
        return getattr(self._presence, name)

    def hears(self, listener) -> None:
        """Don't listen during sounds that could pass for a voice."""
        self._listener = listener
        self._muffle = {name for name, sound in self._sounds.items() if like_speech(*sound)}

    # ---- moods ----------------------------------------------------------------------------------
    def state(self, name: str, text: str = "") -> None:
        self._presence.state(name, text)
        if name == "thinking":
            self._last = time.monotonic()
        # A spoken answer says it's done by itself. A written one gets a sound.
        self.play("done" if name == "speaking" and not self._speaks else MOODS.get(name, ""))

    def alert(self, text: str) -> None:
        self._presence.alert(text)
        self.play("warning")

    def action(self, name: str, point: tuple[int, int] | None) -> None:
        self._presence.action(name, point)
        if time.monotonic() - self._last > MUMBLE:
            self.play("thinking")

    # ---- playing --------------------------------------------------------------------------------
    def play(self, name: str) -> None:
        """Start a sound and carry on. Without speakers, it stays quiet."""
        now = time.monotonic()
        with self._lock:
            if name not in self._sounds or (name == "question" and now - self._asked < AGAIN):
                return
            if name == "question":
                self._asked = now
            rate, samples = self._sounds[name]
            try:
                import sounddevice as sd

                if name in self._muffle:
                    self._listener.deaf_until = now + len(samples) / rate + 0.3
                sd.play(samples, rate)
            except Exception:
                return
            self._last, self._until = now, now + len(samples) / rate + 0.15

    def finish(self) -> None:
        """Let the last sound end before Squawl quits."""
        time.sleep(min(2.0, max(0.0, self._until - time.monotonic())))


def test(title: str | None) -> int:
    """squawl --sound-test"""
    print(f"Sets: {', '.join(sets())}. Pick one with --sounds. Yours go in {mine()}")
    if not title:
        return 0
    try:
        import sounddevice as sd

        for name, (rate, samples) in load(title).items():
            print(f"  {title}: {name}")
            sd.play(samples, rate, blocking=True)
            time.sleep(0.4)
    except Exception as exc:
        print(f"squawl: can't play sounds here ({exc})", file=sys.stderr)
        return 1
    return 0
