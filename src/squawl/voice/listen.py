"""Squawl listens: microphone -> detect when someone speaks -> Whisper turns it into text.

Runs entirely on your device (faster-whisper). Choose the model with
SQUAWL_WHISPER_MODEL (default "base.en"; "small.en" is more accurate, slower) and
the microphone with SQUAWL_MIC (part of its name from `pactl list short sources`, or a
sounddevice number). Without it, Squawl uses the default mic, unless that's a
virtual device (loopback/monitor), in which case it picks a real one, USB first.

With SQUAWL_LISTEN=key the microphone is off until you press the talk key, or Squawl asks
you something. It closes again after one sentence, or a few seconds of silence.
"""

from __future__ import annotations

import os
import queue
import shutil
import subprocess
import sys
import threading
import time
from collections import deque
from typing import Callable, Iterator

import numpy as np

from .. import name
from . import data_dir

RATE = 16000
FRAME = 480  # 30 ms
QUIET_SECONDS = 8.0  # with the talk key: how long to wait for someone to start talking


def _sources() -> tuple[list[str], str]:
    """Microphones known to PipeWire/PulseAudio, and the default one."""
    if not shutil.which("pactl"):
        return [], ""

    def run(*a: str) -> str:
        return subprocess.run(["pactl", *a], capture_output=True, text=True, timeout=5).stdout

    try:
        names = [line.split("\t")[1] for line in run("list", "short", "sources").splitlines() if "\t" in line]
        default = run("get-default-source").strip()
    except (OSError, subprocess.SubprocessError, IndexError):
        return [], ""
    return [n for n in names if not n.endswith(".monitor")], default


def _virtual(name: str) -> bool:
    n = name.lower()
    return any(w in n for w in ("aloop", "loopback", "monitor", "null", "virtual", "echo-cancel-source"))


def pick_mic(wanted: str | None = None) -> str | None:
    """Choose a real microphone. Returns a PipeWire/Pulse source name, or None to
    use the system default. `wanted` (SQUAWL_MIC) picks by part of its name."""
    sources, default = _sources()
    if wanted:
        for s in sources:
            if wanted.lower() in s.lower():
                return s
        return None
    if default and not _virtual(default):
        return default  # the default is a real mic: use it (by name, so ALSA can't redirect it)
    real = [s for s in sources if not _virtual(s)]
    real.sort(key=lambda s: ("usb" not in s.lower(), s))  # webcams/headsets first
    return real[0] if real else None


def by_name(wanted: str) -> int | None:
    """The first microphone with this in its name."""
    import sounddevice as sd

    return next((i for i, d in enumerate(sd.query_devices()) if d["max_input_channels"] and wanted.lower() in d["name"].lower()), None)


class Listener:
    deaf_until = 0.0  # ignore what's heard until then, because Squawl is making a sound like a voice

    def __init__(self, model: str | None = None, mic: str | int | None = None, by_key: bool = False) -> None:
        from faster_whisper import WhisperModel

        self.model = WhisperModel(model or os.environ.get("SQUAWL_WHISPER_MODEL", "base.en"),
                                  device="cpu", compute_type="int8", download_root=str(data_dir("whisper")))
        mic = mic if mic is not None else os.environ.get("SQUAWL_MIC")
        self.source = None  # PipeWire/Pulse source name, when we choose one
        if isinstance(mic, str) and mic.isdigit():
            self.mic = int(mic)  # a sounddevice device number
        elif not shutil.which("pactl"):  # macOS: choose by name, or use the one set in Sound settings
            self.mic = by_name(mic) if mic else None
        else:
            self.source = pick_mic(mic)
            self.mic = "pulse" if self.source else None
            if self.source:
                os.environ["PULSE_SOURCE"] = self.source  # route the "pulse" device to this mic

        self.paused = threading.Event()  # set while Squawl is talking, so it doesn't hear itself
        self.level = 0.0  # current loudness 0..1, for the overlay
        self.started = 0.0  # when the current sentence began (time.monotonic)
        self.hearing = False  # someone is talking, or their words are being worked out
        self.cut = False  # the current sentence was interrupted, by Squawl talking or by its length
        self.by_key = by_key  # only open the microphone when asked to
        self._open = threading.Event()
        self._give_up = float("inf")  # when to close it again if nobody speaks
        self._forced = threading.Event()
        self._closed = threading.Event()

    @property
    def mic_name(self) -> str:
        if self.source:
            return self.source
        if isinstance(self.mic, int):
            import sounddevice as sd

            return sd.query_devices(self.mic)["name"]
        if sys.platform == "darwin":
            import sounddevice as sd

            return sd.query_devices(kind="input")["name"]
        return "system default"

    def push_to_talk(self) -> None:
        """The next thing you say counts as meant for Squawl (no name needed)."""
        self._forced.set()
        self.open()

    def open(self) -> None:
        """Turn the microphone on for one sentence. Does nothing if it's always on."""
        self._open.set()

    def finished(self) -> bool:
        """Should the microphone close now?"""
        return self._closed.is_set() or (time.monotonic() > self._give_up and not self.hearing and not self.paused.is_set())

    def take_forced(self) -> bool:
        forced = self._forced.is_set()
        self._forced.clear()
        return forced

    def close(self) -> None:
        self._closed.set()

    def transcribe(self, audio: np.ndarray) -> str:
        """Speech as text. A quick check first skips typing, thuds and music."""
        from faster_whisper.vad import get_speech_timestamps

        if not get_speech_timestamps(audio):
            return ""
        segments, _ = self.model.transcribe(audio, language="en", beam_size=1, vad_filter=False, hotwords=name() if name() == "Squawl" else f"{name()} Squawl",
                                            condition_on_previous_text=False)
        return " ".join(s.text.strip() for s in segments).strip()

    def utterances(self) -> Iterator[str]:
        """Yield each thing someone says, as text."""
        import sounddevice as sd

        while not self._closed.is_set():
            if self.by_key:
                if not self._open.wait(0.2):
                    continue
                self._open.clear()
                self._give_up = time.monotonic() + QUIET_SECONDS
            frames: queue.Queue[np.ndarray] = queue.Queue()
            heard = None
            with sd.InputStream(samplerate=RATE, channels=1, dtype="float32", blocksize=FRAME, device=self.mic,
                                callback=lambda data, *_, frames=frames: frames.put(data[:, 0].copy())):
                if self.by_key:
                    heard = next(self._sentences(frames), None)
                else:
                    yield from self._sentences(frames)
            self.level, self.hearing = 0.0, False
            if heard:  # the microphone is already off again
                yield heard

    def _sentences(self, frames: "queue.Queue[np.ndarray]") -> Iterator[str]:
        for audio in segment(frames, self, self.finished):
            text = self.transcribe(audio)
            if text and not _noise(text):
                yield text


def _noise(text: str) -> bool:
    """Whisper's usual hallucinations on silence or noise."""
    t = text.lower().strip(" .!?")
    return t in {"", "you", "thank you", "thanks for watching", "bye"} or len(t) < 2


def segment(frames: "queue.Queue[np.ndarray]", listener: Listener, done: Callable[[], bool] | None = None) -> Iterator[np.ndarray]:
    """Cut a stream of 30 ms frames into utterances, using loudness against a
    moving noise floor (simple, no extra models)."""
    floor = 0.004
    pre = deque(maxlen=10)  # keep 300 ms before speech starts
    speech: list[np.ndarray] = []
    loud = quiet = 0
    done = done or listener._closed.is_set
    while not done():
        try:
            f = frames.get(timeout=0.5)
        except queue.Empty:
            continue
        if listener.paused.is_set():  # Squawl started talking
            audio, speech, loud = speech, [], 0
            if len(audio) - quiet > 20:  # over you, after more than about half a second
                listener.cut = True
                yield np.concatenate(audio)
            listener.hearing, quiet = False, 0
            continue
        if not speech and time.monotonic() - frames.qsize() * FRAME / RATE < listener.deaf_until:  # but never cut you off
            pre.clear()
            loud = 0
            continue
        rms = float(np.sqrt(np.mean(f * f)))
        listener.level = min(1.0, rms * 12)
        threshold = max(floor * 3.2, 0.01)
        if not speech:
            floor = floor * 0.995 + rms * 0.005 if rms < threshold else floor
            pre.append(f)
            loud = loud + 1 if rms > threshold else 0
            if loud >= 3:
                speech = list(pre)
                quiet = 0
                listener.hearing = True
                # Frames still in the queue arrived while we were busy transcribing.
                listener.started = time.monotonic() - (len(pre) + frames.qsize()) * FRAME / RATE
            continue
        speech.append(f)
        quiet = quiet + 1 if rms < threshold else 0
        if quiet >= 26 or len(speech) > RATE * 20 // FRAME:  # ~0.8 s of quiet, or 20 s max
            audio = np.concatenate(speech)
            listener.cut = quiet < 26
            speech, loud = [], 0
            pre.clear()
            if len(audio) > RATE * 0.4:
                yield audio
            listener.hearing = False
