"""The interface every platform backend implements.

The agent never talks to the OS directly. It calls a Backend, so adding a
platform (Wayland, macOS, Windows, a remote VM) means adding one class here
without touching the agent loop.

All coordinates are in real screen pixels. Scaling to and from the
screenshot size the model sees is handled in squawl.computer.
"""

from __future__ import annotations

import threading
from abc import ABC, abstractmethod
from typing import Callable, NamedTuple

from PIL import Image


GLANCE = (96, 60)
NOT_ZERO = bytes([1, *range(1, 256)])  # for bytes.translate


class Element(NamedTuple):
    """Something in a window, as the app describes it to screen readers."""

    role: str  # "button", "text field", "row"...
    name: str
    box: tuple[int, int, int, int]  # left, top, right, bottom, in screen pixels
    note: str = ""  # what's in it or how it's set: "on", "selected", its text
    handle: object = None  # the system's own reference to it, to ask about it again

    @property
    def middle(self) -> tuple[int, int]:
        return (self.box[0] + self.box[2]) // 2, (self.box[1] + self.box[3]) // 2


class Backend(ABC):
    name: str = "base"
    system: str = ""  # told to the model, so it uses the right shortcuts
    # What kind of device this backend controls. Squawl's on-screen shape follows it
    # ("computer" -> screen, "phone" -> phone, "home" -> light bulb), so a new
    # device type only needs a backend that sets this.
    kind: str = "computer"
    # How long a click is held down, and how long the pointer rests before it. Some apps
    # miss shorter ones. Squawl lowers it when it clicks many points quickly.
    press_seconds: float = 0.01

    # Squawl itself (a Presence), if it's drawn on this screen.
    mascot = None

    @abstractmethod
    def screen_size(self) -> tuple[int, int]:
        """Return (width, height) of the controlled screen in pixels."""

    @abstractmethod
    def screenshot(self) -> Image.Image:
        """Capture the full screen at native resolution."""

    def locked(self) -> bool:
        """Is the screen locked? Then nothing can be seen or done. False if that can't be told."""
        return False

    def elements(self) -> list[Element] | None:
        """What's showing in the front window, top to bottom. None if the app or device doesn't say.
        Only what a person can see: a web page can put words here that aren't on the screen."""
        return None

    def unchanged(self, element: Element) -> bool:
        """Is this element still in the same place with the same name? Quicker than reading the window
        again. False if it isn't, or if that can't be told."""
        return False

    def open_app(self, name: str) -> str | None:
        """Open an app, or bring it to the front. Returns its name once it's in front, or None if there
        isn't one called that."""
        raise NotImplementedError("Opening apps by name isn't available here. Use the screen.")

    def glance(self, size: tuple[int, int] = GLANCE) -> bytes | None:
        """The screen as that many gray pixels, to notice when it changes. 0 means "can't tell", for where
        Squawl itself is in the way. Taken many times a second, so it has to be quick. None if this
        device can't."""
        return None

    @abstractmethod
    def move(self, x: int, y: int) -> None: ...

    @abstractmethod
    def click(self, button: str, count: int = 1, modifiers: list[str] | None = None) -> None:
        """Click at the current position. button: left | right | middle."""

    @abstractmethod
    def mouse_down(self, button: str = "left") -> None: ...

    @abstractmethod
    def mouse_up(self, button: str = "left") -> None: ...

    @abstractmethod
    def cursor_position(self) -> tuple[int, int]: ...

    @abstractmethod
    def scroll(self, direction: str, amount: int, modifiers: list[str] | None = None) -> None:
        """direction: up | down | left | right; amount: wheel clicks."""

    @abstractmethod
    def type_text(self, text: str) -> None: ...

    @abstractmethod
    def key(self, combo: str, repeat: int = 1) -> None:
        """Press a key or '+'-joined combination such as 'ctrl+s' or 'Return'."""

    @abstractmethod
    def key_down(self, combo: str) -> None: ...

    @abstractmethod
    def key_up(self, combo: str) -> None: ...

    # Optional hooks for sharing the device with a person. The defaults do nothing,
    # so a backend only implements what its platform can do.
    def focus_dropdown(self, x: int, y: int) -> bool:
        """Give the dropdown at this spot the keyboard without opening its list. Only True if it really has it."""
        return False

    def active_window(self) -> str | None:
        """An id for the window that has keyboard focus."""
        return None

    def windows(self) -> set[str] | None:
        """The ids of every open window, hidden ones too. None if this device can't tell."""
        return None

    def front(self) -> list[tuple[int, int, int, int]] | None:
        """Where the app in front is, as (left, top, right, bottom) on the screen: its windows, whatever lies over
        them, and its menu bar if that's somewhere else. None if this device can't tell."""
        return None

    def activate(self, window: str) -> None:
        """Give a window keyboard focus."""

    def typing_goes_to(self, window: str) -> bool:
        """Would a key press land in this window?"""
        return self.active_window() == window

    def for_the_desktop(self, combo: str) -> bool:
        """Is this a shortcut the desktop takes before any window sees it, like Super or Alt+Tab?"""
        keys = {k.lower() for k in combo.split("+")}
        return (bool(keys & {"super", "super_l", "super_r", "meta", "cmd", "print"}) or keys >= {"ctrl", "alt"}
                or keys in ({"alt", "tab"}, {"alt", "shift", "tab"}, {"alt", "f2"}))

    def covers(self, window: str, x: int, y: int) -> bool:
        """Would a click at this point land in this window?"""
        return False

    def paste(self, text: str) -> bool:
        """Insert text at the cursor through the clipboard. False if that's not possible."""
        return False

    def _put_back_soon(self, put_back: Callable[[], None]) -> None:
        """Apps fetch the pasted text a moment after the key press. Squawl doesn't have to wait for that, only your
        clipboard does. Python doesn't quit before it's done."""
        self._putting_back = threading.Timer(0.5, put_back)
        self._putting_back.start()

    def clipboard_is_back(self) -> None:
        """Wait until your clipboard holds what it did before."""
        if timer := getattr(self, "_putting_back", None):
            timer.join()

    def idle_seconds(self) -> float | None:
        """Seconds since the last keyboard or mouse input, if the platform can tell."""
        return None

    def save_focus(self) -> None:
        self._saved_focus = self.active_window()

    def restore_focus(self) -> None:
        if getattr(self, "_saved_focus", None):
            self.activate(self._saved_focus)
