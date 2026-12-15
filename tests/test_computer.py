import math
import threading
import time

import pytest
from PIL import Image

from squawl.backends.base import Backend
from squawl import pace
from squawl.computer import MAX_LONG_EDGE, MAX_VISUAL_TOKENS, STILL, Computer, Stopped, fit_size


class FakeBackend(Backend):
    name = "fake"

    def __init__(self, w=2560, h=1440):
        self.w, self.h, self.calls, self.pos = w, h, [], (0, 0)

    def screen_size(self):
        return self.w, self.h

    def screenshot(self):
        return Image.new("RGB", (self.w, self.h), "white")

    def move(self, x, y):
        self.pos = (x, y)
        self.calls.append(("move", x, y))

    def click(self, button, count=1, modifiers=None):
        self.calls.append(("click", button, count, modifiers))

    def mouse_down(self, button="left"):
        self.calls.append(("down", button))

    def mouse_up(self, button="left"):
        self.calls.append(("up", button))

    def cursor_position(self):
        return self.pos

    def scroll(self, direction, amount, modifiers=None):
        self.calls.append(("scroll", direction, amount))

    def type_text(self, text):
        self.calls.append(("type", text))

    def key(self, combo, repeat=1):
        self.calls.append(("key", combo, repeat))

    def key_down(self, combo):
        self.calls.append(("key_down", combo))

    def key_up(self, combo):
        self.calls.append(("key_up", combo))


def test_fit_size_respects_limits():
    for w, h in [(3840, 2160), (2560, 1440), (1920, 1080), (1280, 800), (5120, 1440)]:
        fw, fh = fit_size(w, h)
        assert max(fw, fh) <= MAX_LONG_EDGE
        assert math.ceil(fw / 28) * math.ceil(fh / 28) <= MAX_VISUAL_TOKENS
        assert abs(fw / fh - w / h) < 0.02


def test_small_screens_are_not_upscaled():
    assert fit_size(1280, 800) == (1280, 800)


def test_click_maps_coordinates_back_to_screen():
    b = FakeBackend(2560, 1440)
    c = Computer(b)
    c.run("left_click", {"coordinate": [c.view_w // 2, c.view_h // 2], "text": "ctrl+shift"})
    move, click = b.calls
    assert abs(move[1] - 1280) <= 2 and abs(move[2] - 720) <= 2
    assert click == ("click", "left", 1, ["ctrl", "shift"])


def test_screenshot_is_scaled_png():
    c = Computer(FakeBackend())
    result = c.run("screenshot", {})
    assert result.content[0]["source"]["media_type"] == "image/jpeg"


def test_cursor_position_is_in_view_space():
    b = FakeBackend(2560, 1440)
    c = Computer(b)
    b.pos = (2560, 1440)
    text = c.run("cursor_position", {}).content[0]["text"]
    assert text == f"X={c.view_w}, Y={c.view_h}"


def test_declined_action_is_reported_and_not_run():
    b = FakeBackend()
    c = Computer(b, confirm=lambda name, args: False)
    result = c.run("type", {"text": "hello"})
    assert result.is_error and b.calls == []


def test_screenshots_skip_confirmation():
    c = Computer(FakeBackend(), confirm=lambda name, args: False)
    assert not c.run("screenshot", {}).is_error


def test_backend_errors_become_tool_errors():
    class Broken(FakeBackend):
        def type_text(self, text):
            raise RuntimeError("no keyboard")

    result = Computer(Broken()).run("type", {"text": "x"})
    assert result.is_error and "no keyboard" in result.content[0]["text"]


class SharedBackend(FakeBackend):
    """A desktop someone else is using too: a focused window and an idle clock."""

    def __init__(self):
        super().__init__()
        self.focused, self.idle = "terminal", 5.0

    def active_window(self):
        return self.focused

    def activate(self, window):
        self.calls.append(("activate", window))
        self.focused = window

    def idle_seconds(self):
        return self.idle

    def click(self, button, count=1, modifiers=None):
        super().click(button, count, modifiers)
        self.focused = "editor"


def test_typing_goes_back_to_the_window_squawl_was_using():
    b = SharedBackend()
    c = Computer(b)
    c.home = "terminal"
    c.run("left_click", {"coordinate": [10, 10]})
    time.sleep(0.2)
    b.focused = "terminal"  # you clicked the terminal to type
    c.run("type", {"text": "hello"})
    assert b.calls[-2:] == [("activate", "editor"), ("type", "hello")]
    b.focused = "editor"
    c.run("left_click", {"coordinate": [10, 10]})
    b.focused = "terminal"  # this time right after its click
    c.run("type", {"text": "again"})
    assert b.calls[-2:] == [("activate", "editor"), ("type", "again")]


def test_a_click_does_not_hold_up_the_next_step():
    c = Computer(SharedBackend())
    c.home, c.gap = "terminal", 0
    start = time.monotonic()
    c.run("left_click", {"coordinate": [10, 10]})
    c.run("screenshot", {})
    assert time.monotonic() - start < 0.09
    c.run("type", {"text": "hi"})  # typing needs to know where, so it waits for that
    assert c.work == "editor"


def test_typing_stays_put_when_you_did_not_take_focus():
    b = SharedBackend()
    c = Computer(b)
    c.home = "terminal"
    c.run("left_click", {"coordinate": [10, 10]})
    b.focused = "save dialog"  # Squawl's own action opened a dialog
    c.run("type", {"text": "notes.txt"})
    assert ("activate", "editor") not in b.calls


def test_squawl_waits_while_you_use_the_keyboard(monkeypatch):
    b = SharedBackend()
    c = Computer(b)
    b.idle = 0.1  # you just pressed a key
    waits = []

    def sleep(s):
        waits.append(s)
        b.idle = 2.0  # then you paused

    monkeypatch.setattr("squawl.computer.time.sleep", sleep)
    c.run("key", {"text": "ctrl+s"})
    assert waits and ("key", "ctrl+s", 1) in b.calls


def test_squawl_does_not_wait_on_its_own_input():
    b = SharedBackend()
    c = Computer(b)
    c.run("key", {"text": "a"})
    b.idle = 0.0  # the idle clock just saw Squawl's own key press
    assert not c._you_are_busy()


# ---- Pace and many clicks ------------------------------------------------------------------------
def test_pace_values():
    assert pace.parse("Fast") == 0 and pace.parse("20") == 0.05
    for bad in ("quick", "0", "-3", "nan", "inf"):
        with pytest.raises(ValueError):
            pace.parse(bad)


def test_pace_steps_from_a_number():
    assert pace.change(1 / 5, "slower") == ("calm", 0.6)
    assert pace.change(1 / 5, "speed up please") == ("normal", 0.05)
    assert pace.change(2.0, "slow down") == ("calm", 2.0)  # already slower than calm: don't speed up


def test_click_points_asks_once_and_clicks_them_all():
    asked = []
    b = FakeBackend()
    c = Computer(b, confirm=lambda name, args: asked.append(name) or True)
    r = c.run("click_points", {"points": [[10, 10], [20, 20], [30, 30]]})
    assert not r.is_error and asked == ["click_points"]
    assert [call for call in b.calls if call[0] == "move"] == [("move", *c._to_screen(p)) for p in ([10, 10], [20, 20], [30, 30])]
    assert len([call for call in b.calls if call[0] == "click"]) == 3


@pytest.mark.parametrize("points", [[], [[1, 1], [99999, 5]], [[-1, 0]], [[1]], "nope"])
def test_bad_points_click_nothing(points):
    b = FakeBackend()
    assert Computer(b).run("click_points", {"points": points}).is_error
    assert b.calls == []


def test_number_caps_clicks_per_second():
    c = Computer(FakeBackend())
    c.gap = pace.parse("50")
    t = time.monotonic()
    c.run("click_points", {"points": [[1, 1]] * 11})
    assert time.monotonic() - t >= 0.2


def test_stop_halfway_through_many_clicks():
    b = FakeBackend()
    c = Computer(b)
    c.gap = 0.05
    threading.Timer(0.12, c.stop_event.set).start()
    with pytest.raises(Stopped):
        c.run("click_points", {"points": [[1, 1]] * 100})
    assert 0 < len([call for call in b.calls if call[0] == "click"]) < 10
    assert b.press_seconds == FakeBackend.press_seconds


def test_long_text_can_be_stopped_halfway():
    b = FakeBackend()
    c = Computer(b)
    b.type_text = lambda text: b.calls.append(("type", text)) or c.stop_event.set()
    with pytest.raises(Stopped):
        c.run("type", {"text": "x" * 1000})
    assert b.calls == [("type", "x" * 100)]


def test_paste_falls_back_to_typing():
    b = FakeBackend()
    r = Computer(b).run("paste_text", {"text": "a" * 250})
    assert not r.is_error and "".join(call[1] for call in b.calls) == "a" * 250


def test_timings_split_the_model_you_and_the_action():
    seen = []
    c = Computer(FakeBackend(), confirm=lambda name, args: time.sleep(0.1) or True)
    c.on_timing = lambda *a: seen.append(a)
    time.sleep(0.05)
    c.run("key", {"text": "a"})
    name, model, you, action = seen[0]
    assert name == "key" and model >= 0.05 and you >= 0.1 and action < 0.1


# ---- waits end early, once the screen has settled ----
BLANK, FULL = bytes([10]) * 5760, bytes([200]) * 5760


def waited(looks, duration=2.0, before=BLANK):
    """How long a wait takes when the screen looks like `looks(seconds since the wait began)`."""
    backend = FakeBackend()
    computer = Computer(backend)
    computer._before = before
    start = time.monotonic()
    backend.glance = lambda: looks(time.monotonic() - start)
    assert not computer.run("wait", {"duration": duration}).is_error
    return time.monotonic() - start


def test_a_wait_ends_when_the_screen_has_settled():
    assert 0.2 + STILL <= waited(lambda t: FULL if t > 0.2 else BLANK) < 0.7 + STILL


def test_a_wait_lasts_when_nothing_happens():
    assert waited(lambda t: BLANK, 0.8) >= 0.8


def test_a_wait_lasts_while_the_screen_keeps_moving():
    assert waited(lambda t: bytes([1 + int(t * 1000) % 250]) * 5760, 0.8) >= 0.8


def test_a_blinking_cursor_is_not_a_change():
    blink = lambda t: (bytes([99, 99]) if int(t * 4) % 2 else BLANK[:2]) + BLANK[2:]  # noqa: E731
    assert waited(blink, 0.8) >= 0.8  # nothing else happened, so the wait lasts
    assert waited(lambda t: blink(t)[:2] + FULL[2:]) < 1.0  # and it doesn't stop a real change from settling


def test_long_waits_are_on_purpose(monkeypatch):
    import squawl.computer

    monkeypatch.setattr(squawl.computer, "SHORT_WAIT", 0.5)
    assert waited(lambda t: FULL, 0.9) >= 0.9


def test_a_wait_without_glances_lasts():
    assert waited(lambda t: None, 0.6) >= 0.6


def test_stop_ends_a_wait():
    backend = FakeBackend()
    computer = Computer(backend)
    computer._before, backend.glance = BLANK, lambda: BLANK
    threading.Timer(0.2, computer.stop_event.set).start()
    start = time.monotonic()
    with pytest.raises(Stopped):
        computer.run("wait", {"duration": 3})
    assert time.monotonic() - start < 1


def test_opening_an_app_asks_first():
    asked, backend = [], FakeBackend()
    backend.open_app = lambda name: "Notes"
    computer = Computer(backend, confirm=lambda name, args: asked.append((name, args)) or True)
    assert computer.run("open_app", {"name": "notes"}).content[0]["text"] == "Notes is in front."
    assert asked == [("open_app", {"name": "notes"})]


def test_opening_apps_is_optional_for_a_backend():
    result = Computer(FakeBackend()).run("open_app", {"name": "Notes"})
    assert result.is_error and "Use the screen" in result.content[0]["text"]
