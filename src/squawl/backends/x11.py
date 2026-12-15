"""Linux X11 backend: screenshots with mss, input with xdotool."""

from __future__ import annotations

import shutil
import subprocess

import mss
from PIL import Image

from .base import Backend

_BUTTONS = {"left": "1", "middle": "2", "right": "3"}
_SCROLL = {"up": "4", "down": "5", "left": "6", "right": "7"}
# Model modifier names -> xdotool key names.
_MODS = {"ctrl": "ctrl", "shift": "shift", "alt": "alt", "super": "super", "cmd": "super", "meta": "super"}


def _xdo(*args: str) -> str:
    result = subprocess.run(["xdotool", *args], check=True, capture_output=True, text=True)
    return result.stdout


def _mod_keys(modifiers: list[str] | None) -> list[str]:
    return [_MODS.get(m.lower(), m) for m in (modifiers or [])]


class X11Backend(Backend):
    name = "linux-x11"

    def __init__(self) -> None:
        if shutil.which("xdotool") is None:
            raise RuntimeError("xdotool not found. Install it (e.g. `sudo apt install xdotool`).")
        self._sct = mss.mss()
        # monitors[0] is the union of all screens; monitors[1] is the primary one.
        self._monitor = self._sct.monitors[1]
        self._saved_window: str | None = None

    def screen_size(self) -> tuple[int, int]:
        return self._monitor["width"], self._monitor["height"]

    def screenshot(self) -> Image.Image:
        shot = self._sct.grab(self._monitor)
        return Image.frombytes("RGB", shot.size, shot.rgb)

    def move(self, x: int, y: int) -> None:
        _xdo("mousemove", str(x + self._monitor["left"]), str(y + self._monitor["top"]))

    def _with_mods(self, modifiers: list[str] | None, action: list[str]) -> None:
        mods = _mod_keys(modifiers)
        for m in mods:
            _xdo("keydown", m)
        try:
            _xdo(*action)
        finally:
            for m in reversed(mods):
                _xdo("keyup", m)

    def click(self, button: str, count: int = 1, modifiers: list[str] | None = None) -> None:
        self._with_mods(modifiers, ["click", "--repeat", str(count), "--delay", "80", _BUTTONS[button]])

    def mouse_down(self, button: str = "left") -> None:
        _xdo("mousedown", _BUTTONS[button])

    def mouse_up(self, button: str = "left") -> None:
        _xdo("mouseup", _BUTTONS[button])

    def cursor_position(self) -> tuple[int, int]:
        out = _xdo("getmouselocation", "--shell")
        values = dict(line.split("=", 1) for line in out.splitlines() if "=" in line)
        return int(values["X"]) - self._monitor["left"], int(values["Y"]) - self._monitor["top"]

    def scroll(self, direction: str, amount: int, modifiers: list[str] | None = None) -> None:
        self._with_mods(modifiers, ["click", "--repeat", str(amount), "--delay", "30", _SCROLL[direction]])

    def type_text(self, text: str) -> None:
        _xdo("type", "--delay", "12", "--", text)

    def key(self, combo: str, repeat: int = 1) -> None:
        _xdo("key", "--repeat", str(repeat), "--", self._combo(combo))

    def key_down(self, combo: str) -> None:
        _xdo("keydown", "--", self._combo(combo))

    def key_up(self, combo: str) -> None:
        _xdo("keyup", "--", self._combo(combo))

    def save_focus(self) -> None:
        try:
            self._saved_window = _xdo("getactivewindow").strip() or None
        except subprocess.CalledProcessError:
            self._saved_window = None

    def restore_focus(self) -> None:
        if self._saved_window:
            try:
                _xdo("windowactivate", "--sync", self._saved_window)
            except subprocess.CalledProcessError:
                pass

    @staticmethod
    def _combo(combo: str) -> str:
        return "+".join(_MODS.get(part.lower(), part) for part in combo.split("+"))
