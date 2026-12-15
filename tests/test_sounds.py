"""Squawl's sounds: the sets that come with it, your own, when they play, and not hearing itself."""

import importlib.util
import queue
import sys
import threading
import time
import types
import wave
from pathlib import Path

import numpy as np
import pytest

from squawl import sounds
from squawl.presence import Presence

ART = Path(__file__).resolve().parent.parent / "art/sounds.py"


@pytest.fixture(autouse=True)
def home(tmp_path, monkeypatch):
    monkeypatch.setenv("XDG_CONFIG_HOME", str(tmp_path))
    monkeypatch.delenv("SQUAWL_SOUNDS", raising=False)
    return tmp_path / "squawl/sounds"


@pytest.fixture
def played(monkeypatch):
    out = []
    monkeypatch.setitem(sys.modules, "sounddevice", types.SimpleNamespace(play=lambda samples, rate, **_: out.append(samples)))
    return out


def save(folder: Path, name: str, samples, rate=16000, width=2):
    folder.mkdir(parents=True, exist_ok=True)
    with wave.open(str(folder / f"{name}.wav"), "wb") as f:
        f.setnchannels(1)
        f.setsampwidth(width)
        f.setframerate(rate)
        f.writeframes(samples.tobytes())


def named(s, played):
    """Which sounds were played."""
    return [next(n for n, (_, x) in s._sounds.items() if x is p) for p in played]


# ---- sets ----
def test_eight_come_with_it():
    assert sounds.sets()[0] == "bubbles" and len(sounds.sets()) == 8


@pytest.mark.parametrize("title", sounds.sets())
def test_every_set_is_whole_short_and_not_loud(title):
    assert {p.stem for p in (Path(sounds.__file__).parent / title).glob("*.wav")} == set(sounds.NAMES)
    for name, (rate, samples) in sounds.load(title).items():
        assert 0.2 < len(samples) / rate < 2.3, name
        assert 0.1 < np.abs(samples / 32768).max() < 0.5, name
        assert abs(int(samples[-1, 0])) < 100, name  # ends without a click


def test_the_files_come_from_the_script():
    spec = importlib.util.spec_from_file_location("art_sounds", ART)
    art = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(art)
    assert sorted(art.SETS) == sorted(sounds.sets())
    made = art.SETS["bubbles"]()
    for name, (rate, samples) in sounds.load("bubbles").items():
        fresh = art.samples(made[name])
        assert rate == art.SAVED and len(fresh) == len(samples)
        assert np.abs(fresh.astype(int) - samples[:, 0]).max() <= 2


def test_choosing(monkeypatch):
    assert sounds.choose() == "bubbles"
    assert sounds.choose("off") is None
    monkeypatch.setenv("SQUAWL_SOUNDS", "droid")
    assert sounds.choose() == "droid" and sounds.choose("glass") == "glass"
    for wrong in ("nope", "../bubbles", "/etc"):
        with pytest.raises(ValueError, match="no sounds called"):
            sounds.choose(wrong)


def test_your_own_set(home):
    save(home / "mine", "wake", np.full(8000, 500, "<i2"))
    assert sounds.choose("mine") == "mine"
    loaded = sounds.load("mine")
    assert loaded["wake"][0] == 16000 and loaded["wake"][1][0, 0] == 500
    assert np.array_equal(loaded["done"][1], sounds.load("bubbles")["done"][1])  # the rest is the default


def test_a_file_it_cannot_use(home):
    save(home / "mine", "wake", np.zeros(100, np.uint8), width=1)
    with pytest.raises(ValueError, match="wake.wav.*16-bit"):
        sounds.load("mine")
    (home / "mine/wake.wav").write_bytes(b"not a wav file")
    with pytest.raises(ValueError, match="wake.wav"):
        sounds.load("mine")


# ---- when they play ----
def test_moods(played):
    s = sounds.Sounds(Presence(), "bubbles")
    for mood in ("idle", "thinking", "working", "listening", "ignored", "done"):
        s.state(mood)
    assert not played
    for mood in ("wake", "asking", "speaking", "oops"):
        s.state(mood)
    s.alert("a trick")
    assert named(s, played) == ["wake", "question", "done", "oops", "warning"]


def test_a_spoken_answer_gets_no_sound(played):
    sounds.Sounds(Presence(), "bubbles", speaks=True).state("speaking", "hello")
    assert not played


def test_asking_before_every_click_sounds_once(played):
    s = sounds.Sounds(Presence(), "bubbles")
    for _ in range(5):
        s.state("asking")
    assert len(played) == 1


def test_it_mumbles_only_during_long_quiet_work(played):
    s = sounds.Sounds(Presence(), "bubbles")
    s.state("thinking")
    s.action("left_click", (1, 2))
    assert not played
    s._last -= sounds.MUMBLE + 1
    s.action("left_click", (1, 2))
    s.action("left_click", (1, 2))
    assert named(s, played) == ["thinking"]


def test_passes_everything_on(played):
    seen = []

    class Seen(Presence):
        def state(self, name, text=""):
            seen.append((name, text))

        def alert(self, text):
            seen.append(("alert", text))

        def action(self, name, point):
            seen.append((name, point))

        def progress(self, text):
            seen.append(("progress", text))

    s = sounds.Sounds(Seen(), "bubbles")
    s.state("asking", "May I?")
    s.alert("careful")
    s.action("scroll", None)
    s.progress("Opening the browser")
    with s.hidden():
        pass
    assert seen == [("asking", "May I?"), ("alert", "careful"), ("scroll", None), ("progress", "Opening the browser")]


def test_no_speakers(monkeypatch):
    monkeypatch.setitem(sys.modules, "sounddevice", None)  # importing it fails
    s = sounds.Sounds(Presence(), "bubbles")
    s.state("oops")
    s.finish()


# ---- not hearing itself ----
def test_only_voice_like_sounds_close_its_ears(played, monkeypatch):
    s = sounds.Sounds(Presence(), "bubbles")
    oops = s._sounds["oops"][1]
    monkeypatch.setattr(sounds, "like_speech", lambda rate, samples: samples is oops)
    ears = types.SimpleNamespace(deaf_until=0.0)
    s.hears(ears)
    s.play("wake")
    assert ears.deaf_until == 0.0
    s.play("oops")
    assert ears.deaf_until > time.monotonic() + 0.3


@pytest.mark.parametrize("deaf, heard", [(60, 0), (-60, 1)])
def test_deaf_ears_hear_nothing(deaf, heard):
    from squawl.voice.listen import FRAME, segment

    frames: queue.Queue = queue.Queue()
    for level in [0.0] * 20 + [0.3] * 40 + [0.0] * 40:
        frames.put(np.full(FRAME, level, np.float32))
    ears = types.SimpleNamespace(paused=threading.Event(), deaf_until=time.monotonic() + deaf, level=0.0, hearing=False, cut=False, started=0.0)
    assert len(list(segment(frames, ears, frames.empty))) == heard
