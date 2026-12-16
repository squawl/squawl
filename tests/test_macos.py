"""The real macOS backend.

The first tests only look things up. The rest use a small window of their own, but macOS has no
private screens, so they move your real mouse for about a minute and only run when asked:

    SQUAWL_TEST_SCREEN=1 .venv/bin/python -m pytest tests/test_macos.py

Run that in an app that may see the screen and use the mouse (System Settings > Privacy & Security).
"""

import json
import os
import subprocess
import sys
import time

import pytest

if sys.platform != "darwin":
    pytest.skip("macOS only", allow_module_level=True)

from test_x11 import APP  # noqa: E402

from squawl.backends import macos  # noqa: E402
from squawl.computer import OFF_LIMITS, Computer  # noqa: E402


# ---- Looking things up ----------------------------------------------------------------------------
@pytest.mark.parametrize("combo,expected", [
    ("cmd+s", (["cmd"], "s")), ("super+c", (["cmd"], "c")), ("Return", ([], "return")), ("ctrl+shift+Tab", (["ctrl", "shift"], "tab")),
    ("Page_Down", ([], "page_down")), ("cmd++", (["cmd", "shift"], "plus")), ("super", (["cmd"], None)), ("option+Left", (["alt"], "left")),
])
def test_key_names(combo, expected):
    assert macos.parse(combo) == expected


def test_unknown_keys_are_refused():
    for combo in ("hyper+x", "a+b", "cmd+nope"):
        with pytest.raises(ValueError):
            macos.parse(combo)


def test_key_codes_match_apples_table():
    """Spot checks against Events.h: one from each run of codes."""
    for key, code in {"a": 0, "v": 9, "b": 11, "t": 17, "1": 18, "5": 23, "6": 22, "0": 29, "p": 35, "l": 37, "m": 46, "=": 24, "-": 27}.items():
        assert macos._KEYS[key] == code, key
    assert all(c in macos._KEYS for c in "abcdefghijklmnopqrstuvwxyz0123456789")


def test_pasting_is_not_a_desktop_shortcut():
    ask = macos.MacBackend.__new__(macos.MacBackend).for_the_desktop
    assert ask("cmd+space") and ask("super+Tab") and ask("ctrl+Up")
    assert not ask("cmd+v") and not ask("cmd+c") and not ask("Return") and not ask("ctrl+alt+x")


def test_hotkeys_fire_once_per_press_and_survive_errors():
    down, heard = set(), []

    def broken():
        heard.append("talk")
        raise RuntimeError("boom")

    keys = macos.HotKeys({"<ctrl>+<alt>+x": lambda: heard.append("stop"), "<ctrl>+<alt>+<space>": broken}, pressed=lambda code: code in down)
    ctrl, alt = 59, 58
    for now in ({ctrl}, {ctrl, alt}, {ctrl, alt, 7}, {ctrl, alt, 7}, {ctrl}, {62, 61, 49}, set(), {ctrl, alt, 7}):  # 62 and 61 are the right-hand keys
        down.clear()
        down.update(now)
        keys.check()
    assert heard == ["stop", "talk", "stop"]


# ---- Using the screen --------------------------------------------------------------------------------
needs_screen = pytest.mark.skipif(not os.environ.get("SQUAWL_TEST_SCREEN"), reason="set SQUAWL_TEST_SCREEN=1 to use the real mouse")


@pytest.fixture
def desk(tmp_path):
    out = tmp_path / "seen.json"
    app = subprocess.Popen([sys.executable, "-c", APP.replace('"800x600+0+0"', '"700x500+200+120"').replace("root.mainloop()", "root.lift(); root.attributes('-topmost', True); root.mainloop()"), str(out)])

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
    time.sleep(1)
    computer = Computer(macos.MacBackend())
    at = lambda x, y: list(computer._to_view(round(x * computer.backend._scale), round(y * computer.backend._scale)))  # noqa: E731
    computer.run("left_click", {"coordinate": at(500, 350)})
    clicks = look(lambda s: s["clicks"])["clicks"]
    assert len(clicks) == 1 and abs(clicks[0][1] - 500) <= 2 and abs(clicks[0][2] - 350) <= 2, clicks
    yield computer, look, at
    app.terminate()
    app.wait(5)


@needs_screen
def test_types_exactly_what_was_asked(desk):
    computer, look, _ = desk
    text = "def greet(name):\n    return f\"Hi, {name}! <3\"  # 100% café\n"
    computer.run("type", {"text": text})
    assert look(lambda s: s["text"] == text)["text"] == text


@needs_screen
def test_many_clicks_all_land_in_order(desk):
    computer, look, at = desk
    points = [at(260 + (i * 37) % 560, 180 + (i * 53) % 380) for i in range(60)]
    assert not computer.run("click_points", {"points": points}).is_error
    got = look(lambda s: len(s["clicks"]) == 61)["clicks"][1:]
    want = [[p / computer.backend._scale for p in computer._to_screen(q)] for q in points]
    assert len(got) == 60 and all(abs(g[1] - w[0]) <= 2 and abs(g[2] - w[1]) <= 2 for g, w in zip(got, want))


@needs_screen
def test_shortcuts_and_paste_give_your_clipboard_back(desk):
    import AppKit

    computer, look, _ = desk
    board = AppKit.NSPasteboard.generalPasteboard()
    before = board.stringForType_(AppKit.NSPasteboardTypeString)
    text = "for i in range(3):\n    print(i)\n" * 100
    assert computer.run("paste_text", {"text": text}).content[0]["text"] == "OK"
    assert look(lambda s: s["text"] == text)["text"] == text
    computer.backend.clipboard_is_back()
    assert board.stringForType_(AppKit.NSPasteboardTypeString) == before
    computer.run("key", {"text": "cmd+a"})
    computer.run("key", {"text": "BackSpace"})
    assert look(lambda s: s["text"] == "")["text"] == ""


@needs_screen
def test_screenshot_shows_the_real_screen(desk):
    computer, _, _ = desk
    shot = computer.backend.screenshot()
    assert shot.size == computer.backend.screen_size()
    assert len(shot.resize((64, 40)).getcolors(64 * 40)) > 20  # without permission it's blank


@needs_screen
def test_keeps_out_of_the_window_where_you_answer(desk):
    computer, look, at = desk
    home = computer.backend.active_window()
    assert home and computer.backend.typing_goes_to(home)
    assert computer.backend.covers(home, *computer._to_screen(at(500, 350)))
    computer.home = home
    for name, args in [("type", {"text": "keep going\n"}), ("key", {"text": "cmd+v"}), ("left_click", {"coordinate": at(500, 350)})]:
        r = computer.run(name, args)
        assert r.is_error and OFF_LIMITS in r.content[0]["text"], name
    assert look()["text"] == "" and len(look()["clicks"]) == 1
    computer.run("key", {"text": "cmd+space"})  # Spotlight takes the keys, so typing is fine there
    time.sleep(1)
    try:
        assert not computer.backend.typing_goes_to(home)
        assert computer.backend.active_window() != home
    finally:
        computer.backend.key("Escape")
        computer.backend.key("Escape")


@needs_screen
def test_scrolling_goes_the_right_way(desk):
    computer, look, at = desk
    lines = "\n".join(f"line {i}" for i in range(300))
    computer.run("paste_text", {"text": lines})  # on a Mac, the view stays at the top after pasting
    top = look(lambda s: s["text"] == lines)["top"]
    computer.run("scroll", {"coordinate": at(500, 350), "scroll_direction": "down", "scroll_amount": 5})
    down = look(lambda s: s["top"] > top)["top"]
    assert down > top
    computer.run("scroll", {"coordinate": at(500, 350), "scroll_direction": "up", "scroll_amount": 2})
    assert look(lambda s: s["top"] < down)["top"] < down


@needs_screen
def test_dragging_selects_text(desk):
    computer, look, at = desk
    computer.run("type", {"text": "one two three four five six seven eight nine ten"})
    look(lambda s: s["text"].endswith("ten"))
    computer.run("left_click_drag", {"start_coordinate": at(206, 158), "coordinate": at(890, 158)})
    computer.run("key", {"text": "BackSpace"})
    assert look(lambda s: len(s["text"]) < 10)["text"] != "one two three four five six seven eight nine ten"


@needs_screen
def test_the_stop_key_is_noticed_from_any_app(desk):
    computer, _, _ = desk
    heard = []
    keys = macos.HotKeys({"<ctrl>+<alt>+x": lambda: heard.append("stop"), "<ctrl>+<alt>+<space>": lambda: heard.append("talk")},
                         state=macos.Q.kCGEventSourceStateCombinedSessionState)  # so it also sees keys sent by this test
    keys.start()
    try:
        for combo in ("x", "ctrl+x", "ctrl+alt+x"):
            computer.backend.key_down(combo)
            time.sleep(0.15)
            computer.backend.key_up(combo)
            time.sleep(0.1)
        assert heard == ["stop"]  # once, however long it's held, and not for part of it
    finally:
        keys.stop()
