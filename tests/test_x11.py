"""The real X11 backend, driving a real window.

These bring what they need: a private, invisible screen (Xvfb) and a small text window from
Python's own tkinter. They never touch your desktop, and don't depend on which apps you have.
Without xvfb or xdotool they're skipped. CI installs both, and fails if they're missing.
    sudo apt install xvfb xdotool xclip
"""

import json
import os
import shutil
import subprocess
import sys
import time
from contextlib import contextmanager

import pytest

from squawl.computer import Computer

pytestmark = pytest.mark.skipif(not sys.platform.startswith("linux"), reason="X11 is tested on Linux")

APP = """
import json, sys, tkinter as tk
root = tk.Tk(); root.geometry("800x600+0+0")
text = tk.Text(root); text.pack(fill="both", expand=True); text.focus_force()
clicks = []
text.bind("<Button>", lambda e: clicks.append([e.num, e.x_root, e.y_root]))
def save():
    with open(sys.argv[1] + ".new", "w") as f: json.dump({"text": text.get("1.0", "end-1c"), "clicks": clicks, "top": text.yview()[0]}, f)
    import os; os.replace(sys.argv[1] + ".new", sys.argv[1]); root.after(30, save)
save(); root.mainloop()
"""


def need(tool):
    if shutil.which(tool) is None:
        if os.environ.get("CI"):
            pytest.fail(f"{tool} is missing on CI")
        pytest.skip(f"needs {tool}")


@contextmanager
def private_screen():
    """An empty X display of our own. The server picks a free number."""
    r, w = os.pipe()
    server = subprocess.Popen(["Xvfb", "-displayfd", str(w), "-screen", "0", "1280x800x24", "-nolisten", "tcp"],
                              pass_fds=[w], stderr=subprocess.DEVNULL)
    os.close(w)
    with os.fdopen(r) as f:
        number = f.readline().strip()
    assert number, "Xvfb didn't start"
    try:
        yield f":{number}"
    finally:
        server.terminate()
        server.wait(5)


@pytest.fixture(scope="module")
def screen():
    need("Xvfb")
    need("xdotool")
    with private_screen() as number:
        yield number


@pytest.fixture
def desk(screen, monkeypatch, tmp_path):
    """(computer, look): Squawl on the private screen, and what the window there has received."""
    pytest.importorskip("tkinter")
    monkeypatch.setenv("DISPLAY", screen)
    from squawl.backends.x11 import X11Backend

    out = tmp_path / "seen.json"
    app = subprocess.Popen([sys.executable, "-c", APP, str(out)])

    def look(done=lambda seen: True):
        seen = {}
        for _ in range(150):
            if out.exists():
                seen = json.loads(out.read_text())
                if done(seen):
                    return seen
            time.sleep(0.03)
        return seen

    look()
    computer = Computer(X11Backend())
    computer.run("left_click", {"coordinate": [200, 200]})
    assert look(lambda s: s["clicks"])["clicks"] == [[1, 200, 200]]
    yield computer, look
    app.terminate()
    app.wait(5)


def test_types_exactly_what_was_asked(desk):
    computer, look = desk
    text = "def greet(name):\n    return f\"Hi, {name}! <3\"  # 100%\n"
    computer.run("type", {"text": text})
    assert look(lambda s: s["text"] == text)["text"] == text


def test_types_more_than_one_chunk(desk):
    computer, look = desk
    text = "The quick brown fox. " * 20
    computer.run("type", {"text": text})
    assert look(lambda s: s["text"] == text)["text"] == text


def test_many_clicks_all_land_in_order(desk):
    computer, look = desk
    computer.gap = 0
    points = [[50 + (i * 37) % 600, 50 + (i * 53) % 400] for i in range(200)]
    assert not computer.run("click_points", {"points": points}).is_error
    clicks = look(lambda s: len(s["clicks"]) == 201)["clicks"][1:]
    assert clicks == [[1, x, y] for x, y in points]


def test_paste_inserts_text_and_gives_your_clipboard_back(desk):
    need("xclip")
    from squawl.backends.x11 import _clip

    computer, look = desk
    _clip("-i", text="mine")
    text = "for i in range(3):\n    print(i)\n" * 100
    assert computer.run("paste_text", {"text": text}).content[0]["text"] == "OK"
    assert look(lambda s: s["text"] == text)["text"] == text
    computer.backend.clipboard_is_back()
    assert _clip("-o") == "mine"
    computer.run("paste_text", {"text": "a"})
    computer.run("paste_text", {"text": "b"})  # right after, so it waits its turn
    assert look(lambda s: s["text"] == text + "ab")["text"] == text + "ab"
    _clip("-i", text="copied since")
    computer.backend.clipboard_is_back()
    assert _clip("-o") == "copied since"


def test_screenshot_shows_the_screen(desk):
    computer, _ = desk
    shot = computer.backend.screenshot()
    assert shot.size == (1280, 800)
    assert shot.getpixel((400, 300)) != shot.getpixel((1200, 750))  # the window, and nothing


def test_knows_which_window_would_get_the_input(desk):
    """Squawl must not type or click in the terminal where you answer it (see test_injection.py)."""
    from Xlib import X, display

    computer, look = desk
    b = computer.backend
    d = display.Display()
    app = d.screen().root.translate_coords(d.screen().root, 200, 200).child
    d.create_resource_object("window", app.id).set_input_focus(X.RevertToParent, X.CurrentTime)
    d.sync()
    terminal = str(app.id)
    assert b.typing_goes_to(terminal) and b.covers(terminal, 200, 200)
    assert not b.covers(terminal, 1200, 750)  # beside it
    assert not b.typing_goes_to("999999999") and not b.covers("not a window", 200, 200)

    computer.home = terminal
    for name, args in [("type", {"text": "keep going\\n"}), ("middle_click", {"coordinate": [200, 200]})]:
        assert computer.run(name, args).is_error
    assert look()["text"] == "" and len(look()["clicks"]) == 1  # only the click that set things up

    menu = d.screen().root.create_window(900, 700, 50, 50, 0, d.screen().root_depth)
    menu.map()
    d.sync()
    assert menu.grab_keyboard(True, X.GrabModeAsync, X.GrabModeAsync, X.CurrentTime) == X.GrabSuccess
    d.sync()
    try:
        assert not b.typing_goes_to(terminal)  # an open menu or app launcher takes the keys instead
    finally:
        d.close()  # lets go of the keyboard, for the tests after this one


def test_scrolling_goes_the_right_way(desk):
    computer, look = desk
    lines = "\n".join(f"line {i}" for i in range(300))
    computer.run("type", {"text": lines})
    look(lambda s: s["text"] == lines and s["top"] > 0.5)
    time.sleep(0.3)  # it may still be scrolling to the last line
    bottom = look()["top"]
    computer.run("scroll", {"coordinate": [200, 200], "scroll_direction": "up", "scroll_amount": 5})
    up = look(lambda s: s["top"] < bottom)["top"]
    assert bottom > 0.5 and up < bottom
    computer.run("scroll", {"coordinate": [200, 200], "scroll_direction": "down", "scroll_amount": 2})
    assert up < look(lambda s: s["top"] > up)["top"] <= bottom


def test_glance_sees_changes_but_not_squawl(desk):
    from types import SimpleNamespace

    from squawl.backends.base import GLANCE
    from squawl.computer import changed

    computer, look = desk
    backend = computer.backend
    look(lambda seen: "text" in seen)
    before = backend.glance()
    assert len(before) == GLANCE[0] * GLANCE[1] and 0 not in before
    assert not changed(before, backend.glance())
    computer.run("left_click", {"coordinate": [100, 100]})
    computer.run("type", {"text": "MMMMMMMMMMMMMMMMMMMMMMMMMMMMMMMMMMMMMMMMMMMMMMMMMMMMM\n" * 8})
    look(lambda seen: seen["text"].count("M") == 53 * 8)
    time.sleep(0.2)
    assert changed(before, backend.glance())
    backend.mascot = SimpleNamespace(areas=lambda: [(0, 0, 800, 600)])  # Squawl is drawn over all of that
    assert 0 in backend.glance() and not changed(before, backend.glance())


def test_a_wait_ends_early_on_a_real_screen(desk):
    computer, look = desk
    look(lambda seen: "text" in seen)
    computer.run("left_click", {"coordinate": [100, 100]})
    computer.run("type", {"text": "WWWWWWWWWWWWWWWWWWWWWWWWWWWWWWWWWWWWWWWWWWWWWWWWWWWWW\n" * 8})
    start = time.monotonic()
    computer.run("wait", {"duration": 3})
    assert time.monotonic() - start < 1.5


def test_open_app_by_name(desk, tmp_path, monkeypatch):
    need("gtk-launch")
    computer, look = desk
    look(lambda seen: "text" in seen)
    apps = tmp_path / "share/applications"
    apps.mkdir(parents=True)
    script = tmp_path / "pad.py"
    script.write_text("import tkinter as tk; r = tk.Tk(); r.title('Pad'); r.geometry('400x300+200+200'); t = tk.Text(r); t.pack(); t.focus_force(); r.after(15000, r.destroy); r.mainloop()")
    (apps / "squawl-test-pad.desktop").write_text(f"[Desktop Entry]\nType=Application\nName=Squawl Test Pad\nExec={sys.executable} {script}\n\n[Desktop Action new]\nName=Other Thing\n")
    (apps / "hidden.desktop").write_text("[Desktop Entry]\nType=Application\nName=Secret Helper\nNoDisplay=true\nExec=true\n")
    monkeypatch.setenv("XDG_DATA_HOME", str(tmp_path / "share"))
    for wrong in ("Other Thing", "Secret Helper", "", str(script)):
        assert computer.run("open_app", {"name": wrong}).is_error
    # Without a window manager nothing reports the active window, so watch for the launch itself.
    opened = []
    monkeypatch.setattr(computer.backend, "active_window", lambda: opened and "pad" or "before")
    real = subprocess.Popen
    monkeypatch.setattr("squawl.backends.x11.subprocess.Popen", lambda cmd, **k: opened.append(cmd) or real(cmd, **k))
    assert computer.run("open_app", {"name": "squawl test pad"}).content[0]["text"] == "Squawl Test Pad is in front."
    assert opened == [["gtk-launch", "squawl-test-pad.desktop"]]
