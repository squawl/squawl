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
    with open(sys.argv[1] + ".new", "w") as f: json.dump({"text": text.get("1.0", "end-1c"), "clicks": clicks}, f)
    import os; os.replace(sys.argv[1] + ".new", sys.argv[1]); root.after(30, save)
save(); root.mainloop()
"""


def need(tool):
    if shutil.which(tool) is None:
        if os.environ.get("CI"):
            pytest.fail(f"{tool} is missing on CI")
        pytest.skip(f"needs {tool}")


@pytest.fixture(scope="module")
def screen():
    """An empty X display of our own. The server picks a free number."""
    need("Xvfb")
    need("xdotool")
    r, w = os.pipe()
    server = subprocess.Popen(["Xvfb", "-displayfd", str(w), "-screen", "0", "1280x800x24", "-nolisten", "tcp"],
                              pass_fds=[w], stderr=subprocess.DEVNULL)
    os.close(w)
    with os.fdopen(r) as f:
        number = f.readline().strip()
    assert number, "Xvfb didn't start"
    yield f":{number}"
    server.terminate()
    server.wait(5)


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
    assert _clip("-o") == "mine"


def test_screenshot_shows_the_screen(desk):
    computer, _ = desk
    shot = computer.backend.screenshot()
    assert shot.size == (1280, 800)
    assert shot.getpixel((400, 300)) != shot.getpixel((1200, 750))  # the window, and nothing
