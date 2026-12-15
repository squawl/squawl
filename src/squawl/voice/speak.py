"""Squawl talks back, using Piper (fast, local, open-source text-to-speech).

The default voice is calm and unhurried. Pick another with SQUAWL_VOICE: any Piper
voice name (https://rhasspy.github.io/piper-samples/) or a path to a .onnx voice
you've trained or have the rights to.
"""

from __future__ import annotations

import os
import re
import threading
from pathlib import Path

from . import data_dir

DEFAULT_VOICE = "en_US-ryan-medium"
DEFAULT_PACE = 1.12  # a little slower than normal: calm, ship's-computer pace


def clean(text: str) -> str:
    """Turn a chat reply into something pleasant to hear."""
    text = re.sub(r"```.*?```", " ", text, flags=re.S)  # skip code blocks
    text = re.sub(r"`([^`]*)`", r"\1", text)
    text = re.sub(r"\[([^\]]+)\]\([^)]+\)", r"\1", text)  # links: keep the words
    text = re.sub(r"https?://\S+", "a link", text)
    text = re.sub(r"[*_#>|]+", " ", text)
    return re.sub(r"\s+", " ", text).strip()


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
        """Yield (sample_rate, int16 numpy array) chunks, one per sentence."""
        for chunk in self.voice.synthesize(clean(text), syn_config=self.config):
            yield self.voice.config.sample_rate, chunk.audio_int16_array

    def speak(self, text: str) -> None:
        """Say `text` out loud; returns when done or when stop() is called."""
        import sounddevice as sd

        if not clean(text):
            return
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
