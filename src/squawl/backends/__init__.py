"""Platform backends. `detect()` picks the right one for this device."""

from __future__ import annotations

import os
import sys

from .base import Backend


def detect() -> Backend:
    if sys.platform.startswith("linux"):
        session = os.environ.get("XDG_SESSION_TYPE", "").lower()
        if session == "wayland" or (os.environ.get("WAYLAND_DISPLAY") and not os.environ.get("DISPLAY")):
            raise RuntimeError(
                "Wayland isn't supported yet. Log in with an X11 session for now "
                "(a Wayland backend via the RemoteDesktop portal is planned)."
            )
        from .x11 import X11Backend

        return X11Backend()
    if sys.platform == "darwin":
        from .macos import MacBackend

        return MacBackend()
    raise RuntimeError(f"No backend for platform {sys.platform!r} yet. Contributions welcome!")


__all__ = ["Backend", "detect"]
