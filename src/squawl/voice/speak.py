"""Squawl talks back, using Piper (fast, local, open-source text-to-speech).

The default voice is calm and unhurried. Pick another with SQUAWL_VOICE: any Piper
voice name (https://rhasspy.github.io/piper-samples/) or a path to a .onnx voice
you've trained or have the rights to. What it says is up to squawl.voice.say.
"""

from __future__ import annotations

import os
import threading
from pathlib import Path

from . import data_dir, say

DEFAULT_VOICE = "en_US-ryan-medium"
DEFAULT_PACE = 1.12  # a little slower than normal: calm, ship's-computer pace
PAUSE = 0.35  # seconds between paragraphs and list items


class Speaker:
    def __init__(self, voice: str | None = None, pace: float | None = None) -> None:
        from piper_tts import PiperVoice, SynthesisConfig

        voice = voice or os.environ.get("SQUAWL_VOICE") or DEFAULT_VOICE
        path = Path(voice)
        if path.suffix != ".onnx":
            folder = data_dir("voices")
            path = folder / f"{voice}.onnx"
            if not path.exists():
                from piper_tts.download_voices import download_voice

                print(f"Downloading voice {voice} (one time)…")
                download_voice(voice, folder)
        self.voice = PiperVoice.load(path)
        self.config = SynthesisConfig(length_scale=pace or float(os.environ.get("SQUAWL_VOICE_PACE", DEFAULT_PACE)))
        self.speaking = threading.Event()
        self._stop = threading.Event()


    def synthesize(self, text: str):
        """Yield (sample_rate, int16 numpy array) chunks: sentences, with a pause between paragraphs."""
        import numpy as np

        rate = self.voice.config.sample_rate
        for i, line in enumerate(say.speakable(text).splitlines()):
            if i:
                yield rate, np.zeros(int(rate * PAUSE), np.int16)
            for chunk in self.voice.synthesize(line, syn_config=self.config):
                yield rate, chunk.audio_int16_array

    def speak(self, text: str) -> None:
        """Say `text` out loud; returns when done or when stop() is called."""
        import sounddevice as sd

        self._stop.clear()
        self.speaking.set()
        try:
            for rate, audio in self.synthesize(text):
                if self._stop.is_set():
                    break
                with sd.OutputStream(samplerate=rate, channels=1, dtype="int16") as out:
                    for i in range(0, len(audio), rate // 10):  # 100 ms blocks, so stop() is quick
                        if self._stop.is_set():
                            break
                        out.write(audio[i:i + rate // 10])
        finally:
            self.speaking.clear()

    def stop(self) -> None:
        self._stop.set()
