"""Squawl's yes/no questions as a system notification (Linux) or alert (macOS) with buttons, for
when you type to it but aren't looking at the terminal. You can still answer in the terminal.

Linux needs notify-send 0.8 or newer. On macOS, notifications with buttons are only for signed
apps, so this uses the system's own alert. Anywhere else, `ask` returns None.
"""

from __future__ import annotations

import functools
import html
import shutil
import signal
import subprocess
import sys
import threading
import time
from typing import Callable

from . import desktop, name

MAC = sys.platform == "darwin"
FITS = 140  # characters a notification shows without cutting anything off
BUTTONS = {"no": "No", "yes": "Yes", "keep going": "Keep going"}  # on a Mac, Return presses the first


def ask(question: str, details: str, answer: Callable[[str], object]) -> Callable[[], None] | None:
    """Show the question. A button calls `answer` once. Returns a function that takes it down."""
    # Never offer Yes for something you can't read in full here.
    whole = not details and len(question) <= FITS
    text = question if whole else question[:FITS] + "\n\nThere's more to read. Answer in the terminal."
    over = threading.Event()

    def pressed(button: str) -> None:
        if button in BUTTONS and not over.is_set():  # a late click must not answer the next question
            answer(button)

    take_down = (_mac if MAC else _linux)(text, list(BUTTONS) if whole else ["no"], pressed)
    if not take_down:
        return None

    def close() -> None:
        over.set()
        take_down()

    return close


def beside(backend, home: str | None):
    """`ask`, but only when you're not already in the terminal (`home`), and without losing your place."""

    def ask_there(question: str, details: str, answer: Callable[[str], object]) -> Callable[[], None] | None:
        if home and backend.active_window() == home:
            return None
        backend.save_focus()
        take_down = ask(question, details, answer)
        if not take_down:
            return None

        def close() -> None:
            take_down()
            if MAC:  # the alert takes the keyboard, and closing it ourselves leaves it with nobody
                time.sleep(0.3)
                if backend.active_window() is None:
                    backend.restore_focus()

        return close

    return ask_there


@functools.cache
def _has_buttons() -> bool:
    if not shutil.which("notify-send"):
        return False
    try:
        return "--action" in subprocess.run(["notify-send", "--help"], capture_output=True, text=True, timeout=5).stdout
    except (OSError, subprocess.SubprocessError):
        return False


def _linux(text: str, buttons: list[str], pressed: Callable[[str], None]) -> Callable[[], None] | None:
    if not _has_buttons():
        return None
    try:
        shown = subprocess.Popen(["notify-send", "--urgency=critical", f"--app-name={name()}", *(f"--action={b}={BUTTONS[b]}" for b in buttons),
                                  "--", f"{name()} asks", html.escape(text, quote=False)],
                                 stdout=subprocess.PIPE, stderr=subprocess.DEVNULL, text=True, env=desktop.YOURS)
    except OSError:
        return None
    threading.Thread(target=lambda: pressed(shown.communicate()[0].strip()), daemon=True).start()

    def take_down() -> None:
        if shown.poll() is None:
            shown.send_signal(signal.SIGINT)  # notify-send then closes the notification

    return take_down


def _mac(text: str, buttons: list[str], pressed: Callable[[str], None]) -> Callable[[], None] | None:
    import CoreFoundation as CF

    labels = dict(zip(("DefaultButtonTitle", "AlternateButtonTitle", "OtherButtonTitle"), (BUTTONS[b] for b in buttons)))
    alert, error = CF.CFUserNotificationCreate(None, 0, 3, None, {"AlertHeader": f"{name()} asks", "AlertMessage": text, **labels})  # 3: plain, no icon badge
    if not alert:
        return None

    def wait() -> None:
        failed, which = CF.CFUserNotificationReceiveResponse(alert, 0, None)
        if not failed and which & 3 < len(buttons):  # 3: closed without a button
            pressed(buttons[which & 3])

    threading.Thread(target=wait, daemon=True).start()
    return lambda: CF.CFUserNotificationCancel(alert) and None
