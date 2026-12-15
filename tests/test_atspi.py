"""Reading a real Linux window by name: a small GTK form on a private screen, with its own D-Bus.

Needs what test_x11 needs, plus GTK 3 for the system's Python. Skipped without it.
    sudo apt install xvfb xdotool python3-gi gir1.2-gtk-3.0 at-spi2-core dbus
"""

import os
import shutil
import subprocess
import sys
import time

import pytest
from test_x11 import need, private_screen

from squawl.computer import Computer

PYTHON = "/usr/bin/python3"
FORM = """
import gi
gi.require_version("Gtk", "3.0")
from gi.repository import GLib, Gtk
w = Gtk.Window(title="Sign up"); w.set_default_size(500, 400); w.move(100, 80)
box = Gtk.VBox(spacing=6); w.add(box)
def add(widget, name=""):
    box.pack_start(widget, 0, 0, 0)
    if name: widget.get_accessible().set_name(name)
    return widget
add(Gtk.Label(label="Full name")); name = add(Gtk.Entry(), "Full name")
secret = add(Gtk.Entry(visibility=False), "Password"); secret.set_text("hunter2")
lunch = add(Gtk.CheckButton(label="I'd like lunch")); done = add(Gtk.Button(label="Sign up now")); hidden = add(Gtk.Button(label="Hidden trick"))
done.connect("clicked", lambda *_: print("signed up", name.get_text(), lunch.get_active(), flush=True))
w.show_all(); hidden.hide(); w.present(); GLib.timeout_add_seconds(40, Gtk.main_quit); Gtk.main()
"""


def has_gtk():
    check = 'import gi; gi.require_version("Gtk", "3.0"); from gi.repository import Gtk'
    return os.path.exists(PYTHON) and subprocess.run([PYTHON, "-c", check], capture_output=True).returncode == 0


@pytest.fixture
def form(monkeypatch):
    if not sys.platform.startswith("linux") or not shutil.which("dbus-daemon") or not has_gtk():
        pytest.skip("needs GTK 3 and D-Bus")
    pytest.importorskip("jeepney")
    need("Xvfb")
    need("xdotool")
    bus = subprocess.Popen(["dbus-daemon", "--session", "--print-address", "--nofork"], stdout=subprocess.PIPE, stderr=subprocess.DEVNULL, text=True)
    monkeypatch.setenv("DBUS_SESSION_BUS_ADDRESS", bus.stdout.readline().strip())
    for name in ("AT_SPI_BUS_ADDRESS", "NO_AT_BRIDGE", "WAYLAND_DISPLAY"):
        monkeypatch.delenv(name, raising=False)
    with private_screen() as number:
        monkeypatch.setenv("DISPLAY", number)
        monkeypatch.setenv("GDK_BACKEND", "x11")
        app = subprocess.Popen([PYTHON, "-c", FORM], stdout=subprocess.PIPE, stderr=subprocess.DEVNULL, text=True)
        from squawl.backends.x11 import X11Backend

        for _ in range(100):
            window = subprocess.run(["xdotool", "search", "--onlyvisible", "--name", "Sign up"], capture_output=True, text=True).stdout.split()
            if window:
                break
            time.sleep(0.1)
        subprocess.run(["xdotool", "windowfocus", window[-1]], check=True)
        backend = X11Backend()
        monkeypatch.setattr(backend, "active_window", lambda: window[-1])  # there's no window manager to ask
        computer = Computer(backend)
        for _ in range(50):  # the app makes its list once somebody is listening
            if not computer.run("read_window", {}).is_error:
                break
            time.sleep(0.1)
        yield computer, app
        app.terminate()
        app.wait(5)
    bus.terminate()
    bus.wait(5)


def why(backend):
    """Squawl carries on without an app's list, whatever is wrong with it. A test should say what it was."""
    from squawl.backends.atspi import A, Atspi

    try:
        reader = backend._atspi or Atspi()
        app = reader._app(int(subprocess.run(["xdotool", "getwindowpid", backend.active_window()], capture_output=True, text=True).stdout))
        return [(item[-4:], item[0]) for item in reader.ask(app, "/org/a11y/atspi/cache", A + "Cache", "GetItems")[0]]
    except Exception as exc:
        return repr(exc)


def test_a_real_form_by_name(form):
    computer, app = form

    def said():
        return computer.run("read_window", {}).content[0]["text"]

    assert all(line in said() for line in ('text field "Full name"', 'password field "Password"', 'checkbox "I\'d like lunch" (off)', 'button "Sign up now"'))
    assert "Hidden trick" not in said() and "hunter2" not in said()
    assert computer.run("click_element", {"name": "Hidden trick"}).is_error
    assert not computer.run("click_element", {"name": "Full name"}).is_error
    computer.run("type", {"text": "Maya"})
    assert not computer.run("click_element", {"name": "I'd like lunch"}).is_error
    for _ in range(30):  # a slow computer needs a moment
        if '"Full name" (Maya)' in (text := said()) and '"I\'d like lunch" (on)' in text:
            break
        time.sleep(0.1)
    else:
        pytest.fail(f"{text}\n{why(computer.backend)}")
    button = computer._find("Sign up now")
    assert computer.backend.unchanged(button) and not computer.backend.unchanged(button._replace(name="Something else"))
    computer.run("click_element", {"name": "Sign up now"})
    assert app.stdout.readline().strip() == "signed up Maya True"


def test_without_the_service(monkeypatch):
    if not sys.platform.startswith("linux"):
        pytest.skip("Linux only")
    need("Xvfb")
    need("xdotool")
    monkeypatch.setenv("DBUS_SESSION_BUS_ADDRESS", "unix:path=/nonexistent")
    with private_screen() as number:
        monkeypatch.setenv("DISPLAY", number)
        from squawl.backends.x11 import X11Backend

        assert X11Backend().elements() is None
