"""How Squawl shows what it's doing. The terminal-only default does nothing;
the overlay (squawl.overlay) draws Squawl on the screen.

States: idle, listening, thinking, working, speaking, asking, done, oops, ignored.
"""

from __future__ import annotations

from contextlib import contextmanager
from typing import Iterator


class Presence:
    def state(self, name: str, text: str = "") -> None:
        """Squawl's mood/activity. `text` is shown in a speech bubble when given."""

    def action(self, name: str, point: tuple[int, int] | None) -> None:
        """Squawl is about to act; `point` is the screen pixel it acts on, if any."""

    def heard(self, text: str, addressed: bool) -> None:
        """Show what the microphone heard (and whether it was meant for Squawl)."""

    def progress(self, text: str) -> None:
        """A short note while Squawl works ("Opening the browser")."""

    def alert(self, text: str) -> None:
        """Something on the screen tried to trick Squawl. Stays up for a while."""

    def device(self, kind: str) -> None:
        """The kind of device Squawl is working on (sets its shape)."""

    def window(self) -> int | None:
        """The system's number for the window Squawl is drawn in, if there is one."""
        return None

    def areas(self) -> list[tuple[int, int, int, int]]:
        """Where on the screen it's drawing, in pixels: left, top, right, bottom. May lag a moment."""
        return []

    @contextmanager
    def hidden(self) -> Iterator[None]:
        """Hide Squawl while a screenshot is taken."""
        yield

    def close(self) -> None:
        pass
