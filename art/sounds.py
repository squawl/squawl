"""Squawl's sounds, made from math. No recordings and no samples.

    python art/sounds.py                  make every set
    python art/sounds.py bubbles droid    make only these
    python art/sounds.py --play bubbles   listen to a set

A set is six short sounds: wake, question, done, oops, warning and thinking. They're written to
src/squawl/sounds/<set>/<sound>.wav. To make your own, write a function like `bubbles` below that
returns the six, put @sounds above it, and run this with its name.

Each sound is a `mix` of layers: (the second it starts, what plays). What plays comes from an
instrument: voice, glass, sparkle, whistle, bubble, choir, synth or hush. Pitches are in Hz, and a
list of pitches is a glide through them.
"""

from __future__ import annotations

import sys
import wave
from pathlib import Path

import numpy as np

RATE = 44100
SAVED = 22050  # nothing here goes above 11 kHz, and it halves the files
OUT = Path(__file__).resolve().parent.parent / "src/squawl/sounds"
NAMES = ("wake", "question", "done", "oops", "warning", "thinking")
SETS: dict = {}


def sounds(make):
    """Adds a set. `murmur_glass` becomes murmur-glass, and `glass_notes` glass: the instrument has the short name."""
    SETS[make.__name__.removesuffix("_notes").replace("_", "-")] = make
    return make


# ---- building blocks ------------------------------------------------------------------------------
# A mouth shape is three resonances, (Hz, width, strength). They're what makes an "oo" an "oo".
MOUTH = {
    "m": [(260, 90, 1.0), (1000, 200, 0.03), (2200, 300, 0.01)],
    "oo": [(320, 110, 1.0), (800, 150, 0.35), (2300, 300, 0.05)],
    "o": [(470, 130, 1.0), (900, 160, 0.50), (2500, 300, 0.07)],
    "ah": [(760, 170, 1.0), (1250, 200, 0.60), (2600, 320, 0.15)],
    "eh": [(560, 150, 1.0), (1800, 220, 0.45), (2600, 320, 0.20)],
    "ee": [(310, 110, 1.0), (2250, 250, 0.40), (3000, 350, 0.25)],
}


def clock(seconds: float):
    return np.arange(int(RATE * seconds)) / RATE


def glide(points: list[float], n: int):
    """A smooth curve through the points, n samples long."""
    p = np.asarray([*points, points[-1]], float)
    t = np.linspace(0, len(points) - 1, n)
    i = np.clip(t.astype(int), 0, max(0, len(points) - 2))
    f = t - i
    f = f * f * (3 - 2 * f)
    return p[i] * (1 - f) + p[i + 1] * f


def turning(hz):
    """The angle of a wave whose pitch changes over time."""
    return 2 * np.pi * np.cumsum(hz) / RATE


def edges(t, seconds: float, rise: float, fall: float):
    """Fades in and out, so nothing clicks."""
    return np.clip(np.minimum(t / rise, (seconds - t) / fall), 0, 1)


def mouth_moves(shapes: list[str], n: int):
    return [[glide([MOUTH[s][j][k] for s in shapes], n) for k in range(3)] for j in range(3)]


# ---- instruments ------------------------------------------------------------------------------------
def voice(pitch, shapes, seconds, loud=1.0, size=1.25):
    """One murmured syllable. A bigger `size` is a smaller creature."""
    t = clock(seconds)
    n = len(t)
    hz = glide(pitch, n) * (1 + 0.012 * np.sin(2 * np.pi * 6.2 * t) * np.linspace(0, 1, n))  # a little wobble
    angle, moves, out = turning(hz), mouth_moves(shapes, n), np.zeros(n)
    for k in range(1, 34):
        f = hz * k
        strength = sum(s / (1 + ((f - c * size) / (w * size)) ** 2) for c, w, s in moves) / k**0.55
        out += np.where(f < RATE / 2.3, strength, 0) * np.sin(angle * k)
    out *= np.clip(np.minimum(1, t / 0.035) * np.minimum(1, (seconds - t) / min(0.09, seconds / 2)), 0, 1) ** 1.3
    return loud * out / np.abs(out).max()


def glass(hz, seconds, loud=1.0, bend=1.0):
    """A soft glassy note."""
    t = clock(seconds)
    angle = turning(hz * np.geomspace(1, bend, len(t)))
    return loud * np.sin(angle + 1.1 * np.exp(-t * 14) * np.sin(2 * angle)) * np.exp(-t * 5 / seconds) * np.minimum(1, t / 0.006)


def sparkle(notes, step=0.032, loud=0.09):
    """A quick run of rounded square waves: a wink at old consoles."""
    t = clock(step)
    return loud * np.concatenate([np.round(np.tanh(2.5 * np.sin(2 * np.pi * hz * t)) * 7) / 7 * np.exp(-t * 18) * np.minimum(1, t / 0.003) for hz in notes])


def whistle(pitch, seconds, loud=1.0, warble=0.0, rate=30):
    """A droid's quick, pure whistle."""
    t = clock(seconds)
    angle = turning(glide(pitch, len(t)) * (1 + warble * np.sin(2 * np.pi * rate * t)))
    return loud * (np.sin(angle) + 0.22 * np.sin(2 * angle) + 0.08 * np.sin(3 * angle)) * edges(t, seconds, 0.008, 0.02)


def bubble(hz, seconds=0.12, loud=1.0, up=1.9):
    """A round drop. The pitch shoots up as it closes, or sinks if `up` is below 1."""
    t = clock(seconds)
    angle = turning(hz * (1 + (up - 1) * (t / seconds) ** 2.2))
    return loud * (np.sin(angle) + 0.15 * np.sin(2 * angle)) * np.exp(-t * 2.6 / seconds) * np.minimum(1, t / 0.004)


def choir(parts, shapes, seconds, loud=1.0):
    """Several voices at once, each doubled a hair out of tune."""
    voices = [voice([hz * (1 + d) for hz in part], shapes, seconds, size=1.1) for part in parts for d in (-0.006, 0.006)]
    return loud * sum(voices) / len(voices) ** 0.6


def synth(notes, shapes, seconds, loud=1.0):
    """A chord that moves its mouth, like a vocoder with no words."""
    t = clock(seconds)
    moves, out = mouth_moves(shapes, len(t)), np.zeros(len(t))
    for hz in (note * detune for note in notes for detune in (0.996, 1.004)):
        for k in range(1, int(9000 / hz) + 1):
            if k < 40:
                out += sum(s / (1 + ((hz * k - c) / (w * 0.7)) ** 2) for c, w, s in moves) / k**0.4 * np.sin(2 * np.pi * hz * k * t + k)
    return loud * out / np.abs(out).max() * edges(t, seconds, 0.02, 0.08)


def hush(shapes, seconds, loud=1.0, size=1.3):
    """Breath, shaped by a mouth."""
    t, block, random = clock(seconds), 1024, np.random.default_rng(3)
    n = len(t)
    moves, out = mouth_moves(shapes, n), np.zeros(n + block)
    hz, window = np.fft.rfftfreq(block, 1 / RATE), np.hanning(block)
    for i in range(0, n - 1, block // 4):
        shape = sum(s[i] / (1 + ((hz - c[i] * size) / (w[i] * 1.3)) ** 2) for c, w, s in moves)
        out[i:i + block] += np.fft.irfft(np.fft.rfft(random.normal(size=block) * window) * shape, block)
    out = out[:n]
    return loud * out / np.abs(out).max() * np.clip(np.sin(np.pi * t / seconds), 0, 1) ** 0.8


def mix(*layers, room=0.16, tail=0.45):
    """Puts layers together in a small soft room."""
    dry = np.zeros(max(int(RATE * at) + len(x) for at, x in layers) + int(RATE * tail))
    for at, x in layers:
        i = int(RATE * at)
        dry[i:i + len(x)] += x
    m, size = int(RATE * tail), len(dry) + int(RATE * tail)
    echo = np.random.default_rng(7).normal(size=m) * np.exp(-np.linspace(0, 6.5, m))
    echo = np.fft.irfft(np.fft.rfft(echo) / (1 + (np.fft.rfftfreq(m, 1 / RATE) / 3200) ** 2), m)
    echo /= np.sqrt((echo**2).sum())
    out = dry + room * np.fft.irfft(np.fft.rfft(dry, size) * np.fft.rfft(echo, size), size)[:len(dry)]
    return np.tanh(1.1 * out / np.abs(out).max()) / np.tanh(1.1) * 0.42


# ---- the sets -----------------------------------------------------------------------------------------
@sounds
def bubbles():
    """What a blob would sound like. Wet, round bloops."""
    climb = [(i * 0.085, bubble(hz, 0.12, 0.9)) for i, hz in enumerate((392, 494, 587, 784))]
    knock = [(i * 0.15, bubble(hz, 0.12, up=1.25)) for i, hz in enumerate((900, 700, 900, 700))]
    mumble = ((0, 300, 0.6), (0.14, 410, 0.5), (0.33, 350, 0.55), (0.41, 620, 0.3), (0.63, 280, 0.6), (0.8, 470, 0.4), (0.87, 800, 0.2))
    return {
        "wake": mix((0, bubble(330, 0.14)), (0.11, bubble(560, 0.12, 0.9)), (0.2, bubble(980, 0.08, 0.35)), room=0.2),
        "question": mix((0, bubble(380, 0.13)), (0.16, bubble(470, 0.13)), (0.31, bubble(620, 0.2, up=2.4)), room=0.2),
        "done": mix(*climb, (0.36, bubble(1175, 0.13, 0.7)), (0.45, bubble(1568, 0.09, 0.3)), (0.5, bubble(1976, 0.07, 0.2)), room=0.24),
        "oops": mix((0, bubble(420, 0.16, up=0.6)), (0.17, bubble(300, 0.18, up=0.55)), (0.37, bubble(200, 0.36, 1.1, up=0.45)),
                    (0.66, bubble(700, 0.06, 0.25)), (0.73, bubble(900, 0.05, 0.18)), room=0.2),
        "warning": mix(*knock, (0.6, bubble(420, 0.24, up=0.7)), room=0.15),
        "thinking": mix(*[(at, bubble(hz, 0.1, loud)) for at, hz, loud in mumble], room=0.26),
    }


@sounds
def droid():
    """A chirpy little robot. Fast sliding whistles with a murmur underneath."""
    chatter = ((0, 900, 1.2, 0.07), (0.11, 1200, 0.85, 0.06), (0.2, 1000, 1.35, 0.09), (0.4, 1400, 0.8, 0.06), (0.5, 1150, 1.1, 0.1), (0.72, 850, 0.9, 0.12))
    return {
        "wake": mix((0, whistle([900, 1500, 1250], 0.11)), (0.13, whistle([1300, 2100], 0.12)), (0, voice([300, 420], ["m", "eh"], 0.22, 0.35))),
        "question": mix((0, whistle([1100, 1000], 0.08)), (0.1, whistle([1250, 1150], 0.08)), (0.21, whistle([1100, 1500, 2300], 0.24, 1, 0.02)),
                        (0.2, voice([330, 520], ["oo", "ee"], 0.25, 0.35))),
        "done": mix((0, whistle([1200, 1700], 0.07)), (0.08, whistle([1500, 2000], 0.07)), (0.16, whistle([1800, 2400], 0.07)),
                    (0.26, whistle([2400, 1600, 2700, 2500], 0.3, 1, 0.025, 22)), (0.26, voice([480, 620], ["m", "ee"], 0.28, 0.35))),
        "oops": mix((0, whistle([1700, 1200], 0.12)), (0.15, whistle([1300, 850], 0.14)), (0.32, whistle([950, 420], 0.4, 1, 0.05, 17)),
                    (0.32, voice([300, 180], ["o", "oo"], 0.4, 0.4))),
        "warning": mix(*[(i * 0.13, whistle([2300, 1500], 0.1)) for i in range(4)], (0.55, whistle([1500, 1900], 0.16, 1, 0.06, 40)),
                       (0, voice([520, 480], ["eh", "ah"], 0.5, 0.3))),
        "thinking": mix(*[(at, whistle([hz, hz * slide], long, 0.5)) for at, hz, slide, long in chatter]),
    }


def _murmur() -> dict[str, list]:
    """A small creature with no words: "mmwah?", "mba-mba-mwee!", "uh-ohhh"."""
    return {
        "wake": [(0, voice([300, 290, 430], ["m", "oo", "ah"], 0.30))],
        "question": [(0, voice([330, 320], ["m", "oo"], 0.15, 0.8)), (0.17, voice([340, 360, 540], ["m", "eh", "ee"], 0.30))],
        "done": [(0, voice([360, 420], ["m", "ah"], 0.13, 0.8)), (0.14, voice([420, 480], ["m", "ah"], 0.13, 0.9)), (0.28, voice([480, 640, 600], ["m", "ee", "eh"], 0.30))],
        "oops": [(0, voice([420, 340], ["m", "oo"], 0.18, 0.9)), (0.2, voice([330, 290, 190], ["m", "o", "oo"], 0.46))],
        "warning": [(0, voice([520, 500], ["m", "eh"], 0.13)), (0.17, voice([520, 500], ["m", "eh"], 0.13)), (0.36, voice([560, 430], ["m", "ah"], 0.26))],
        "thinking": [(0, voice([250, 265], ["m", "oo"], 0.16, 0.6)), (0.2, voice([285, 270], ["m", "o"], 0.13, 0.5)), (0.36, voice([260, 300], ["m", "oo"], 0.2, 0.55)),
                     (0.62, voice([240, 225], ["m", "m"], 0.24, 0.5))],
    }


@sounds
def murmur():
    """A small creature. No beeps, just little syllables."""
    return {name: mix(*layers) for name, layers in _murmur().items()}


@sounds
def murmur_glass():
    """The murmur with a glassy echo and a quiet 8-bit sparkle."""
    shine = {
        "wake": [(0.2, glass(880, 0.45, 0.28)), (0.22, sparkle([1319, 1760]))],
        "question": [(0.36, glass(1109, 0.45, 0.26, 1.03)), (0.4, sparkle([1109, 1661]))],
        "done": [(0.34, glass(1245, 0.6, 0.3)), (0.38, sparkle([1245, 1568, 1865, 2489]))],
        "oops": [(0.22, glass(330, 0.5, 0.22, 0.8)), (0.42, sparkle([659, 494, 330]))],
        "warning": [(0, glass(932, 0.16, 0.35)), (0.17, glass(932, 0.16, 0.35)), (0.36, glass(698, 0.4, 0.3)), (0.5, sparkle([1865, 1397]))],
        "thinking": [(0.5, glass(784, 0.4, 0.1)), (0.5, sparkle([1568]))],
    }
    return {name: mix(*layers, *shine[name], room=0.22, tail=0.55) for name, layers in _murmur().items()}


@sounds
def glass_notes():
    """A calm device from the future. Soft notes, no voice."""
    return {
        "wake": mix((0, glass(587, 0.28, 0.7)), (0.07, glass(880, 0.45)), room=0.3, tail=0.6),
        "question": mix((0, glass(740, 0.25, 0.8)), (0.13, glass(988, 0.45, 1, 1.03)), room=0.3, tail=0.6),
        "done": mix((0, glass(587, 0.3, 0.7)), (0.08, glass(740, 0.3, 0.8)), (0.16, glass(880, 0.3, 0.9)), (0.24, glass(1175, 0.6)), room=0.32, tail=0.7),
        "oops": mix((0, glass(494, 0.35, 0.9, 0.94)), (0.16, glass(330, 0.6, 1, 0.86)), room=0.3, tail=0.6),
        "warning": mix((0, glass(932, 0.18)), (0.14, glass(932, 0.18)), (0.32, glass(698, 0.5)), room=0.25, tail=0.5),
        "thinking": mix((0, glass(440, 0.3, 0.5)), (0.22, glass(523, 0.3, 0.4)), (0.44, glass(392, 0.4, 0.45)), room=0.4, tail=0.7),
    }


@sounds
def tiny_choir():
    """Three small voices in harmony."""
    return {
        "wake": mix((0, choir([[330, 349], [415, 440], [494, 523]], ["m", "oo", "ah"], 0.42)), room=0.34, tail=0.8),
        "question": mix((0, choir([[294], [370], [440]], ["m", "oo"], 0.2, 0.8)), (0.2, choir([[330, 392], [415, 494], [494, 587]], ["oo", "ee"], 0.42)), room=0.34, tail=0.8),
        "done": mix((0, choir([[349], [440], [523]], ["m", "ah"], 0.18, 0.8)), (0.18, choir([[392], [494], [587]], ["m", "ah"], 0.18, 0.9)),
                    (0.36, choir([[523], [659], [784]], ["m", "ah", "ee"], 0.6)), room=0.36, tail=1),
        "oops": mix((0, choir([[415, 392], [494, 466]], ["m", "oo"], 0.24, 0.9)), (0.25, choir([[349, 277], [415, 330], [494, 370]], ["o", "oo"], 0.6)), room=0.36, tail=0.9),
        "warning": mix((0, choir([[440], [466], [622]], ["eh", "eh"], 0.15)), (0.2, choir([[440], [466], [622]], ["eh", "eh"], 0.15)),
                       (0.42, choir([[415, 392], [440, 415], [587, 554]], ["ah", "oo"], 0.4)), room=0.28, tail=0.7),
        "thinking": mix((0, choir([[262], [330]], ["m", "m"], 0.4, 0.5)), (0.4, choir([[294], [349]], ["m", "oo"], 0.36, 0.45)),
                        (0.78, choir([[247], [330]], ["oo", "m"], 0.5, 0.45)), room=0.4, tail=0.9),
    }


@sounds
def talking_synth():
    """A chord that talks without words."""
    mumble = ((0, [147, 220], ["oo", "o"]), (0.17, [165, 247], ["o", "oo"]), (0.34, [147, 220], ["oo", "ah"]), (0.62, [131, 196], ["o", "oo"]), (0.79, [147, 220], ["oo", "m"]))
    return {
        "wake": mix((0, synth([220, 330, 440], ["oo", "ah"], 0.24)), (0.2, glass(1320, 0.4, 0.22)), room=0.2),
        "question": mix((0, synth([196, 294, 392], ["oo", "o"], 0.14, 0.9)), (0.17, synth([247, 370, 494], ["o", "ah", "ee"], 0.3)), room=0.2),
        "done": mix((0, synth([220, 277, 330], ["oo", "ah"], 0.13)), (0.14, synth([247, 311, 370], ["oo", "ah"], 0.13)), (0.28, synth([330, 415, 494], ["oo", "ah", "ee"], 0.4)),
                    (0.34, glass(1661, 0.6, 0.22)), room=0.24, tail=0.6),
        "oops": mix((0, synth([247, 294, 349], ["ah", "oo"], 0.2)), (0.22, synth([165, 196, 233], ["ah", "o", "oo"], 0.46)), room=0.2),
        "warning": mix(*[(i * 0.16, synth([233, 330, 466], ["ee", "eh"], 0.12)) for i in range(3)], (0.52, synth([196, 277, 392], ["eh", "oo"], 0.3)), room=0.15),
        "thinking": mix(*[(at, synth(notes, shapes, 0.13, 0.5)) for at, notes, shapes in mumble], room=0.24),
    }


@sounds
def whisper():
    """Breathy and very quiet."""
    def low(pitch, shapes, seconds, loud=0.5):
        return voice(pitch, shapes, seconds, loud, size=1.1)

    return {
        "wake": mix((0, hush(["oo", "ah"], 0.3, 0.5)), (0.02, low([260, 350], ["m", "ah"], 0.28)), room=0.1),
        "question": mix((0, hush(["m", "oo"], 0.16, 0.4)), (0, low([270, 265], ["m", "oo"], 0.16, 0.45)), (0.19, hush(["eh", "ee"], 0.3, 0.5)), (0.19, low([280, 420], ["m", "ee"], 0.28)), room=0.1),
        "done": mix((0, hush(["oo", "ah"], 0.2, 0.4)), (0, low([300, 350], ["m", "ah"], 0.18)), (0.21, hush(["ah", "ee"], 0.36, 0.5)), (0.21, low([390, 470], ["m", "ah", "ee"], 0.34)), room=0.12),
        "oops": mix((0, low([330, 280], ["m", "oo"], 0.18)), (0.2, hush(["ah", "oo"], 0.5, 0.6)), (0.2, low([280, 170], ["o", "oo"], 0.42)), room=0.1),
        "warning": mix((0, hush(["ee", "eh"], 0.13, 0.9)), (0.17, hush(["ee", "eh"], 0.13, 0.9)), (0, low([420, 400], ["m", "eh"], 0.13)), (0.17, low([420, 400], ["m", "eh"], 0.13)),
                       (0.36, low([440, 340], ["m", "ah"], 0.28, 0.6)), room=0.1),
        "thinking": mix((0, hush(["m", "oo"], 0.3, 0.3)), (0.05, low([200, 215], ["m", "oo"], 0.2, 0.35)), (0.38, low([225, 205], ["m", "o"], 0.22, 0.35)), (0.66, hush(["oo", "m"], 0.4, 0.3)), room=0.1),
    }


# ---- files ----------------------------------------------------------------------------------------------
def samples(sound):
    """As 16-bit samples at the saved rate, without the silence at the end."""
    sound = sound[:len(sound) // 2 * 2]
    half = np.fft.irfft(np.fft.rfft(sound)[:len(sound) // 4 + 1], len(sound) // 2) / 2
    loud = np.flatnonzero(np.abs(half) > 0.002)
    half = half[:min(len(half), loud[-1] + 1)]
    fade = min(len(half), SAVED // 50)
    half[-fade:] *= np.linspace(1, 0, fade)
    return (np.clip(half, -1, 1) * 32767).astype("<i2")


def main(args: list[str]) -> int:
    play = "--play" in args
    wanted = [a for a in args if a != "--play"] or list(SETS)
    if unknown := [w for w in wanted if w not in SETS]:
        print(f"No set called {', '.join(unknown)}. There's {', '.join(SETS)}.", file=sys.stderr)
        return 1
    for title in wanted:
        made = SETS[title]()
        if missing := set(NAMES) ^ set(made):
            print(f"{title}: a set needs exactly {', '.join(NAMES)}. Check {', '.join(sorted(missing))}.", file=sys.stderr)
            return 1
        print(f"{title}: {SETS[title].__doc__}")
        for name in NAMES:
            data = samples(made[name])
            if play:
                import sounddevice

                print(f"  {name}")
                sounddevice.play(data, SAVED, blocking=True)
                continue
            (OUT / title).mkdir(parents=True, exist_ok=True)
            with wave.open(str(OUT / title / f"{name}.wav"), "wb") as f:
                f.setnchannels(1)
                f.setsampwidth(2)
                f.setframerate(SAVED)
                f.writeframes(data.tobytes())
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
