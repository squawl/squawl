"""The interface every platform backend implements.

The agent never talks to the OS directly. It calls a Backend, so adding a
platform (Wayland, macOS, Windows, a remote VM) means adding one class here
without touching the agent loop.

All coordinates are in real screen pixels. Scaling to and from the
screenshot size the model sees is handled in squawl.computer.
"""

from __future__ import annotations

from abc import ABC, abstractmethod

from PIL import Image


class Backend(ABC):
    name: str = "base"
    # What kind of device this backend controls. Squawl's on-screen shape follows it
    # ("computer" -> screen, "phone" -> phone, "home" -> light bulb), so a new
    # device type only needs a backend that sets this.
    kind: str = "computer"

    @abstractmethod
    def screen_size(self) -> tuple[int, int]:
        """Return (width, height) of the controlled screen in pixels."""

    @abstractmethod
    def screenshot(self) -> Image.Image:
        """Capture the full screen at native resolution."""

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

    # Optional hooks. Asking the user to confirm an action in the terminal moves
    # keyboard focus to the terminal, so backends that can should remember the
    # focused window before the prompt and restore it after.
    def save_focus(self) -> None:
        pass

    def restore_focus(self) -> None:
        pass
