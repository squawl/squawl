"""How fast Squawl works: the pause between its mouse and keyboard actions, in seconds."""

from __future__ import annotations

import re

PACES = {"calm": 0.6, "normal": 0.05, "fast": 0.0}

# The whole sentence has to be about pace, so "speed up the video" is still a task.
_SOFTEN = r"(?:\s+(?:a (?:bit|little)|please|now))*\W*$"
SLOWER = re.compile(r"^\W*(?:please\s+)?(?:slow down|(?:go |work )?slower)" + _SOFTEN, re.I)
FASTER = re.compile(r"^\W*(?:please\s+)?(?:speed up|hurry up|(?:go |work )?faster)" + _SOFTEN, re.I)


def parse(text: str) -> float:
    """"calm", "normal", "fast", or the most clicks per second ("20")."""
    text = text.strip().lower()
    if text in PACES:
        return PACES[text]
    try:
        rate = float(text)
    except ValueError:
        rate = 0.0
    if not 0 < rate < float("inf"):
        raise ValueError(f"pace must be {', '.join(PACES)} or a number of clicks per second, not {text!r}")
    return 1 / rate


def change(gap: float, request: str) -> tuple[str, float] | None:
    """The next pace up or down if that's what the request asks for, as (name, gap)."""
    if SLOWER.match(request):
        slower = [(name, g) for name, g in PACES.items() if g > gap]
        return min(slower, key=lambda p: p[1], default=("calm", gap))
    if FASTER.match(request):
        faster = [(name, g) for name, g in PACES.items() if g < gap]
        return max(faster, key=lambda p: p[1], default=("fast", gap))
    return None
