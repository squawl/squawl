"""A desktop of Squawl's own, on Linux: an invisible screen where it works while you use yours, or
while yours is locked or you're logged out.

    squawl --own-desktop "Find the cheapest train to Berlin on Friday and save it in trains.txt"

It can't see or touch your windows. It isn't a sandbox, though: it's the same user, so it can open and
change the same files. Apps there start fresh, and browsers get a profile of their own, so you aren't
signed in to anything. Snaps don't start there, because they ask the login session first.

Needs an invisible X server and a small window manager:
    sudo apt install xvfb openbox xauth
"""

from __future__ import annotations

import os
import secrets
import shutil
import subprocess
import sys
import tempfile
import time
from contextlib import contextmanager
from pathlib import Path
from typing import Iterator

from .voice import data_dir

SIZE = "1920x1080x24"
MANAGERS = ("openbox", "xfwm4", "metacity", "marco", "icewm", "fluxbox")
# The desktop you're logged in to, if there is one: notifications still go there.
YOURS: dict[str, str] | None = None
_TELLS_WHERE_YOU_ARE = ("WAYLAND_DISPLAY", "XDG_SESSION_ID", "SESSION_MANAGER", "DESKTOP_STARTUP_ID", "AT_SPI_BUS_ADDRESS", "GNOME_TERMINAL_SCREEN")

# Services that belong to a login. Here they'd never answer, and apps would wait 25 seconds for each. It
# also keeps your saved passwords out of reach.
_NOT_HERE = ("org.freedesktop.secrets", "org.gnome.keyring", "org.freedesktop.impl.portal.Secret", "org.kde.kwalletd5", "org.kde.kwalletd6",
             "org.freedesktop.portal.Desktop", "org.freedesktop.impl.portal.desktop.gnome", "org.freedesktop.impl.portal.desktop.gtk", "org.freedesktop.impl.portal.desktop.kde")
_BUS = """<!DOCTYPE busconfig PUBLIC "-//freedesktop//DTD D-Bus Bus Configuration 1.0//EN" "http://www.freedesktop.org/standards/dbus/1.0/busconfig.dtd">
<busconfig>
  <type>session</type>
  <listen>unix:path={folder}/bus</listen>
  <auth>EXTERNAL</auth>
  <servicedir>{folder}/services</servicedir>
  <standard_session_servicedirs/>
  <policy context="default"><allow send_destination="*"/><allow receive_sender="*"/><allow own="*"/></policy>
</busconfig>
"""


def missing() -> list[str]:
    """What has to be installed first."""
    need = {"Xvfb": "xvfb", "xauth": "xauth", "dbus-daemon": "dbus"}
    return [package for tool, package in need.items() if not shutil.which(tool)] + ([] if any(map(shutil.which, MANAGERS)) else ["openbox"])


def _wait_for_manager(display: str, process: subprocess.Popen) -> None:
    from Xlib.display import Display

    screen = Display(display)
    try:
        running = screen.intern_atom("_NET_SUPPORTING_WM_CHECK")
        for _ in range(100):  # up to five seconds
            if screen.screen().root.get_full_property(running, 0):
                return
            if process.poll() is not None:
                break
            time.sleep(0.05)
    finally:
        screen.close()
    raise RuntimeError(f"The window manager ({Path(process.args[0]).name}) didn't start on Squawl's own desktop.")


@contextmanager
def yours() -> Iterator[None]:
    """For the moment, act on the desktop you're logged in to instead of Squawl's own."""
    if not YOURS:
        yield
        return
    now = dict(os.environ)
    os.environ.clear()
    os.environ.update(YOURS)
    try:
        yield
    finally:
        os.environ.clear()
        os.environ.update(now)


@contextmanager
def own() -> Iterator[str]:
    """Start it, and point this process and everything it starts at it."""
    global YOURS
    if not sys.platform.startswith("linux"):
        raise RuntimeError("Squawl's own desktop works only on Linux for now.")
    if packages := missing():
        raise RuntimeError(f"Squawl's own desktop needs a few programs first:  sudo apt install {' '.join(packages)}")
    before, started = dict(os.environ), []
    with tempfile.TemporaryDirectory(prefix="squawl-desktop-") as folder:
        try:
            # A password for the screen, so other users of this computer can't look in.
            os.environ["XAUTHORITY"] = str(Path(folder, "xauthority"))
            Path(folder, "xauthority").touch(mode=0o600)
            r, w = os.pipe()
            key = secrets.token_hex(16)
            server_key = Path(folder, "server")
            server_key.touch(mode=0o600)
            subprocess.run(["xauth", "-f", str(server_key)], input=f"add :0 . {key}\n", text=True, capture_output=True, check=True)
            started.append(subprocess.Popen(["Xvfb", "-displayfd", str(w), "-screen", "0", SIZE, "-nolisten", "tcp", "-auth", str(server_key)],
                                            pass_fds=[w], stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL, start_new_session=True))
            os.close(w)
            with os.fdopen(r) as f:
                number = f.readline().strip()
            if not number:
                raise RuntimeError("The invisible screen didn't start.")
            display = f":{number}"
            subprocess.run(["xauth", "-f", os.environ["XAUTHORITY"]], input=f"add {display} . {key}\n", text=True, capture_output=True, check=True)
            for name in _TELLS_WHERE_YOU_ARE:
                os.environ.pop(name, None)
            os.environ.update(DISPLAY=display, XDG_SESSION_TYPE="x11", GDK_BACKEND="x11", QT_QPA_PLATFORM="xcb", MOZ_ENABLE_WAYLAND="0",
                              # Otherwise a browser that's already open on your desktop would open the page there.
                              CHROME_CONFIG_HOME=str(data_dir("desktop", "chrome")), MOZ_NO_REMOTE="1", SQUAWL_OWN_DESKTOP="1")
            # Its own message bus, so apps that are open on your desktop don't answer instead.
            Path(folder, "services").mkdir()
            for service in _NOT_HERE:
                Path(folder, "services", f"{service}.service").write_text(f"[D-BUS Service]\nName={service}\nExec=/bin/false\n")
            Path(folder, "bus.conf").write_text(_BUS.format(folder=folder))
            bus = subprocess.Popen(["dbus-daemon", f"--config-file={folder}/bus.conf", "--nofork", "--print-address"], stdout=subprocess.PIPE, stderr=subprocess.DEVNULL, text=True, start_new_session=True)
            started.append(bus)
            os.environ["DBUS_SESSION_BUS_ADDRESS"] = bus.stdout.readline().strip()
            manager = next(filter(None, map(shutil.which, MANAGERS)))
            started.append(subprocess.Popen([manager], stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL, start_new_session=True))
            _wait_for_manager(display, started[-1])
            YOURS = before if before.get("DBUS_SESSION_BUS_ADDRESS") else None
            yield display
        finally:
            os.environ.clear()
            os.environ.update(before)
            YOURS = None
            for process in reversed(started):  # apps quit when their screen goes away
                process.terminate()
            for process in started:
                try:
                    process.wait(5)
                except subprocess.TimeoutExpired:
                    process.kill()
