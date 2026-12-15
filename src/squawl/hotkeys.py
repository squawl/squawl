"""Global hotkeys that work from any app.

  SQUAWL_STOP_KEY (default Ctrl+Alt+X): stop whatever Squawl is doing, right now.
  SQUAWL_TALK_KEY (default Ctrl+Alt+Space): talk to Squawl without saying its name.

Keys use pynput's format, e.g. "<ctrl>+<alt>+x".
"""

from __future__ import annotations

import os
import sys
from typing import Callable

from . import desktop

STOP_KEY = "<ctrl>+<alt>+x"
TALK_KEY = "<ctrl>+<alt>+<space>"


def pretty(combo: str) -> str:
    names = {"alt": "Option", "cmd": "Command"} if sys.platform == "darwin" else {}
    return "+".join(names.get(p, p.capitalize()) for p in (k.strip("<>") for k in combo.split("+")))


def start(on_stop: Callable[[], None], on_talk: Callable[[], None] | None = None):
    """Start listening for the hotkeys in the background. Returns the listener (call .stop())."""
    keys = {os.environ.get("SQUAWL_STOP_KEY", STOP_KEY): on_stop}
    if on_talk:
        keys[os.environ.get("SQUAWL_TALK_KEY", TALK_KEY)] = on_talk
    if sys.platform == "darwin":
        from .backends.macos import HotKeys

        listener = HotKeys(keys)
    else:
        from pynput import keyboard

        listener = keyboard.GlobalHotKeys(keys)
        listener.daemon = True
        with desktop.yours():  # your keyboard, even while Squawl works on a desktop of its own
            listener.start()
            listener.wait()
        return listener
    listener.start()
    return listener
