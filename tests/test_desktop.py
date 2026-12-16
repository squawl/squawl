"""Squawl's own desktop: a real one, started and taken down again."""

import os
import shutil
import subprocess
import sys
import time
from pathlib import Path

import pytest

from squawl import desktop

pytestmark = pytest.mark.skipif(not sys.platform.startswith("linux"), reason="Linux only")
ready = pytest.mark.skipif(bool(sys.platform.startswith("linux") and desktop.missing()), reason="needs xvfb, xauth, dbus and openbox")


@pytest.fixture(autouse=True)
def home(tmp_path, monkeypatch):
    monkeypatch.setenv("XDG_DATA_HOME", str(tmp_path))


@ready
def test_it_starts_works_and_goes_away():
    from squawl.backends.x11 import X11Backend
    from squawl.computer import Computer

    before = dict(os.environ)
    with desktop.own() as display:
        assert os.environ["DISPLAY"] == display != before.get("DISPLAY")
        assert os.environ.get("DBUS_SESSION_BUS_ADDRESS") != before.get("DBUS_SESSION_BUS_ADDRESS")
        folder = Path(os.environ["XAUTHORITY"]).parent
        backend = X11Backend()
        assert backend.screen_size() == (1920, 1080) and not backend.locked()
        app = subprocess.Popen([sys.executable, "-c", "import tkinter as tk; r = tk.Tk(); r.title('Pad'); r.geometry('400x300+50+50'); r.after(20000, r.destroy); r.mainloop()"])
        for _ in range(100):
            if backend.active_window():  # there's a window manager to say so
                break
            time.sleep(0.05)
        assert backend.active_window()
        assert not Computer(backend).run("screenshot", {}).is_error
        # Without the password, nobody gets in.
        stranger = subprocess.run(["xdotool", "getdisplaygeometry"], env={**os.environ, "XAUTHORITY": "/dev/null"}, capture_output=True)
        assert stranger.returncode != 0
        assert folder.stat().st_mode & 0o077 == 0
    assert dict(os.environ) == before
    assert app.wait(5) is not None  # its apps close with it
    assert not folder.exists()


@ready
def test_it_is_taken_down_after_a_mistake():
    before = dict(os.environ)
    with pytest.raises(ZeroDivisionError):
        with desktop.own():
            raise ZeroDivisionError
    assert dict(os.environ) == before and desktop.YOURS is None


@ready
def test_your_own_desktop_is_still_reachable(monkeypatch):
    monkeypatch.setenv("DBUS_SESSION_BUS_ADDRESS", "unix:path=/yours")
    monkeypatch.setenv("DISPLAY", ":77")
    with desktop.own() as display:
        with desktop.yours():
            assert os.environ["DISPLAY"] == ":77"
        assert os.environ["DISPLAY"] == display and desktop.YOURS["DBUS_SESSION_BUS_ADDRESS"] == "unix:path=/yours"


def test_it_says_what_to_install(monkeypatch):
    monkeypatch.setattr(shutil, "which", lambda tool: None)
    with pytest.raises(RuntimeError, match="sudo apt install xvfb xauth dbus openbox"):
        with desktop.own():
            pass


@ready
def test_snaps_are_refused_with_a_reason(tmp_path, monkeypatch):
    from squawl.backends.x11 import X11Backend

    apps = tmp_path / "snapd" / "desktop" / "applications"
    apps.mkdir(parents=True)
    (apps / "surf_surf.desktop").write_text("[Desktop Entry]\nName=Surf Browser\nExec=surf\nCategories=Network;WebBrowser;\n")
    able = tmp_path / "usr" / "applications"
    able.mkdir(parents=True)
    (able / "wave.desktop").write_text("[Desktop Entry]\nName=Wave\nExec=wave\nCategories=GTK;Network;WebBrowser;\n")
    (able / "mail.desktop").write_text("[Desktop Entry]\nName=Mail\nExec=mail\nCategories=GTK;Network;Email;\n")
    monkeypatch.setenv("XDG_DATA_DIRS", f"{tmp_path / 'snapd' / 'desktop'}:{tmp_path / 'usr'}")
    with desktop.own():
        backend = X11Backend()
        assert "empty desktop" in backend.system
        with pytest.raises(RuntimeError, match=r"snap.* can: Wave\.$"):
            backend.open_app("surf")
        assert backend.open_app("no such thing") is None


@ready
def test_it_knows_which_windows_are_open():
    from squawl.backends.x11 import X11Backend

    with desktop.own():
        backend = X11Backend()
        before = backend.windows()
        app = subprocess.Popen([sys.executable, "-c", "import tkinter as tk; r = tk.Tk(); r.geometry('300x200'); r.after(8000, r.destroy); r.mainloop()"])
        try:
            end = time.monotonic() + 6
            while time.monotonic() < end and not (backend.active_window() in (new := (backend.windows() or set()) - before) and backend.front()):
                time.sleep(0.1)
            assert len(new) == 1
            (x0, y0, x1, y1), = backend.front()
            assert 300 <= x1 - x0 < 340 and 200 <= y1 - y0 < 260 and x0 >= 0 and y0 >= 0
        finally:
            app.kill()
