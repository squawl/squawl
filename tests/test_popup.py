"""Yes/no questions as notifications. A stand-in notify-send plays the desktop."""

import os
import sys
import threading
import time

import pytest
from test_voice import make

from squawl import popup

pytestmark = pytest.mark.skipif(sys.platform == "win32", reason="needs a shell")


@pytest.fixture
def desktop(tmp_path, monkeypatch):
    """A fake notify-send: logs what it was given, then presses the button in `press`, or waits."""
    tool = tmp_path / "notify-send"
    tool.write_text(f'''#!/bin/sh
if [ "$1" = --help ]; then echo "--action"; exit; fi
printf '%s\\n' "$@" > {tmp_path}/shown
trap 'echo closed > {tmp_path}/closed; exit' INT
if [ -f {tmp_path}/press ]; then cat {tmp_path}/press; exit; fi
i=0; while [ $i -lt 100 ]; do sleep 0.05; i=$((i+1)); done
''')
    tool.chmod(0o755)
    monkeypatch.setenv("PATH", f"{tmp_path}{os.pathsep}{os.environ['PATH']}")
    monkeypatch.setattr(popup, "MAC", False)
    popup._has_buttons.cache_clear()
    yield tmp_path
    popup._has_buttons.cache_clear()


def until(true, seconds=3.0):
    end = time.monotonic() + seconds
    while time.monotonic() < end:
        if true():
            return True
        time.sleep(0.02)
    return False


def asked(desktop, args=None):
    s = make()[0]
    s.listener, s.popup = None, popup.ask
    return s, s.confirm("left_click" if args is None else "type", args or {"coordinate": [1, 2]})


@pytest.mark.parametrize("button, allowed", [("yes", True), ("no", "no"), ("keep going", True)])
def test_buttons(desktop, button, allowed):
    (desktop / "press").write_text(button + "\n")
    s, result = asked(desktop)
    assert result == allowed
    assert s.trust_task == (button == "keep going")


def test_no_yes_button_for_what_does_not_fit(desktop):
    (desktop / "press").write_text("no\n")
    _, result = asked(desktop, {"text": "rm -rf ~/everything\n" * 5})
    shown = (desktop / "shown").read_text()
    assert result == "no"
    assert "--action=no=No" in shown and "yes" not in shown and "keep going" not in shown
    assert "Answer in the terminal" in shown


def test_words_from_a_page_stay_plain_text(desktop):
    (desktop / "press").write_text("no\n")
    asked(desktop, {"text": "<b>hi</b>"})
    assert "&lt;b&gt;hi" in (desktop / "shown").read_text()


def test_answering_in_the_terminal_takes_it_down(desktop):
    s = make()[0]
    s.listener, s.popup = None, popup.ask
    threading.Thread(target=lambda: until(lambda: (desktop / "shown").exists()) and time.sleep(0.2) or s.answer("yes")).start()
    assert s.confirm("left_click", {"coordinate": [1, 2]}) is True
    assert until(lambda: (desktop / "closed").exists())


def test_a_late_click_answers_nothing(desktop):
    (desktop / "press").write_text("yes\n")
    got, real = [], popup.subprocess.Popen

    class Slow(real):
        def communicate(self, *a, **k):
            out = super().communicate(*a, **k)
            time.sleep(0.3)
            return out

    popup.subprocess.Popen = Slow
    try:
        popup.ask("Okay to click there?", "", got.append)()
    finally:
        popup.subprocess.Popen = real
    time.sleep(0.6)
    assert got == []


def test_without_notifications(monkeypatch, tmp_path):
    monkeypatch.setattr(popup, "MAC", False)
    monkeypatch.setenv("PATH", str(tmp_path))
    popup._has_buttons.cache_clear()
    assert popup.ask("Okay?", "", print) is None
    popup._has_buttons.cache_clear()


class Window:
    """Just enough of a backend to know which window has the keyboard."""

    def __init__(self, active):
        self.active, self.saved, self.restored = active, None, False

    def active_window(self):
        return self.active

    def save_focus(self):
        self.saved = self.active

    def restore_focus(self):
        self.restored = True


def test_no_popup_when_you_are_in_the_terminal(desktop):
    assert popup.beside(Window("terminal"), "terminal")("Okay?", "", print) is None
    assert not (desktop / "shown").exists()
    close = popup.beside(Window("browser"), "terminal")("Okay?", "", print)
    assert until(lambda: (desktop / "shown").exists())
    close()


@pytest.mark.parametrize("after, restored", [(None, True), ("another window", False)])
def test_the_keyboard_goes_back(monkeypatch, after, restored):
    monkeypatch.setattr(popup, "MAC", True)
    monkeypatch.setattr(popup, "_mac", lambda text, buttons, pressed: lambda: None)
    w = Window("browser")
    close = popup.beside(w, "terminal")("Okay?", "", print)
    w.active = after  # nobody has it, or you went somewhere else yourself
    close()
    assert w.restored is restored
