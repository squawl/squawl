"""macOS backend: mouse, keyboard and windows through Apple's own APIs (Quartz and Accessibility).

macOS asks you to allow two things, for the app Squawl runs in (usually Terminal):
System Settings > Privacy & Security > Screen & System Audio Recording, and > Accessibility.

Coordinates are real screen pixels, as everywhere in Squawl. macOS counts in points, which are
two pixels wide on Retina screens, so they're converted on the way in and out.
"""

from __future__ import annotations

import os
import subprocess
import sys
import threading
import time
from typing import Callable

import AppKit
import ApplicationServices as AX
import mss
import Quartz as Q
from PIL import Image

from .base import GLANCE, NOT_ZERO, Backend

ALLOW = """macOS hasn't allowed Squawl to {what} yet.
Open System Settings > Privacy & Security and turn on the app you run Squawl in (usually Terminal) under:
  - Screen & System Audio Recording
  - Accessibility
Then quit that app completely and open it again."""

_BUTTONS = {
    "left": (Q.kCGMouseButtonLeft, Q.kCGEventLeftMouseDown, Q.kCGEventLeftMouseUp, Q.kCGEventLeftMouseDragged),
    "right": (Q.kCGMouseButtonRight, Q.kCGEventRightMouseDown, Q.kCGEventRightMouseUp, Q.kCGEventRightMouseDragged),
    "middle": (Q.kCGMouseButtonCenter, Q.kCGEventOtherMouseDown, Q.kCGEventOtherMouseUp, Q.kCGEventOtherMouseDragged),
}
# Name -> (flag, key code). Models say super or meta for Command.
_MODS = {
    "cmd": (Q.kCGEventFlagMaskCommand, 55), "shift": (Q.kCGEventFlagMaskShift, 56), "alt": (Q.kCGEventFlagMaskAlternate, 58),
    "ctrl": (Q.kCGEventFlagMaskControl, 59), "fn": (Q.kCGEventFlagMaskSecondaryFn, 63),
}
_MOD_NAMES = {"command": "cmd", "super": "cmd", "super_l": "cmd", "super_r": "cmd", "meta": "cmd", "win": "cmd", "option": "alt", "opt": "alt",
              "alt_l": "alt", "alt_r": "alt", "control": "ctrl", "control_l": "ctrl", "control_r": "ctrl", "shift_l": "shift", "shift_r": "shift"}
# Where keys are on the keyboard (US layout), by the names the other backends use.
_KEYS = {
    "return": 36, "enter": 36, "kp_enter": 76, "tab": 48, "space": 49, "backspace": 51, "escape": 53, "esc": 53, "delete": 117,
    "home": 115, "end": 119, "page_up": 116, "pageup": 116, "prior": 116, "page_down": 121, "pagedown": 121, "next": 121,
    "left": 123, "right": 124, "down": 125, "up": 126, "caps_lock": 57, "insert": 114, "help": 114,
    "f1": 122, "f2": 120, "f3": 99, "f4": 118, "f5": 96, "f6": 97, "f7": 98, "f8": 100, "f9": 101, "f10": 109, "f11": 103, "f12": 111,
    **dict(zip("asdfhgzxcv", range(10))), **dict(zip("bqweryt", range(11, 18))), **dict(zip("123465=97-80]ou[ip", range(18, 36))),
    "l": 37, "j": 38, "'": 39, "k": 40, ";": 41, "\\": 42, ",": 43, "/": 44, "n": 45, "m": 46, ".": 47, "`": 50,
    "plus": 24, "equal": 24, "minus": 27, "slash": 44, "period": 47, "comma": 43, "semicolon": 41, "apostrophe": 39, "grave": 50,
    "bracketleft": 33, "bracketright": 30, "backslash": 42,
}
_NEEDS_SHIFT = {"plus", "+"}
_DESKTOP = [{"cmd", "space"}, {"cmd", "tab"}, {"cmd", "shift", "tab"}, {"ctrl", "up"}, {"ctrl", "down"}, {"ctrl", "left"}, {"ctrl", "right"},
            {"cmd", "alt", "d"}, {"cmd", "alt", "escape"}, {"cmd", "shift", "3"}, {"cmd", "shift", "4"}, {"cmd", "shift", "5"}]


def parse(combo: str) -> tuple[list[str], str | None]:
    """"ctrl+shift+Tab" as (["ctrl", "shift"], "tab"). Command alone is (["cmd"], None)."""
    parts = combo.lower().replace("++", "+plus").split("+") if combo != "+" else ["plus"]
    names = [_MOD_NAMES.get(p, p) for p in parts if p]
    mods, keys = [n for n in names if n in _MODS], [n for n in names if n not in _MODS]
    if len(keys) > 1:
        raise ValueError(f"one key at a time, with modifiers: {combo!r}")
    if keys and keys[0] not in _KEYS:
        raise ValueError(f"unknown key {keys[0]!r}")
    if keys and keys[0] in _NEEDS_SHIFT and "shift" not in mods:
        mods.append("shift")
    return mods, keys[0] if keys else None


class MacBackend(Backend):
    name = "macos"
    system = "macOS"

    def __init__(self) -> None:
        # Each check also makes macOS show its own dialog the first time.
        if not Q.CGPreflightScreenCaptureAccess() and not Q.CGRequestScreenCaptureAccess():
            raise RuntimeError(ALLOW.format(what="see the screen"))
        if not AX.AXIsProcessTrustedWithOptions({AX.kAXTrustedCheckOptionPrompt: True}):
            raise RuntimeError(ALLOW.format(what="use the mouse and keyboard"))
        display = Q.CGMainDisplayID()
        bounds, mode = Q.CGDisplayBounds(display), Q.CGDisplayCopyDisplayMode(display)
        self._left, self._top = bounds.origin.x, bounds.origin.y
        self._size = (Q.CGDisplayModeGetPixelWidth(mode), Q.CGDisplayModeGetPixelHeight(mode))
        self._scale = self._size[0] / bounds.size.width
        self._sct = mss.MSS() if hasattr(mss, "MSS") else mss.mss()
        self._source = Q.CGEventSourceCreate(Q.kCGEventSourceStatePrivate)  # your held keys don't mix in
        self._held: str | None = None  # the mouse button being held, for drags

    # ---- screen -----------------------------------------------------------------------------------
    def screen_size(self) -> tuple[int, int]:
        return self._size

    def screenshot(self) -> Image.Image:
        shot = self._sct.grab(self._sct.monitors[1])
        img = Image.frombytes("RGB", shot.size, shot.bgra, "raw", "BGRX")
        return img if img.size == self._size else img.resize(self._size)

    def open_app(self, name: str) -> str | None:
        wanted = name.strip().removesuffix(".app")
        if not wanted or "/" in wanted:  # an app's name, not a file: opening a script would run it
            return None
        if subprocess.run(["open", "-a", wanted], capture_output=True, timeout=20).returncode:
            return None
        for _ in range(60):  # up to three seconds
            # macOS sometimes doesn't say who has the keyboard. Then go by the topmost window.
            pid = self._focused_process() or next((p for p, *_ in self._windows()), None)
            app = AppKit.NSRunningApplication.runningApplicationWithProcessIdentifier_(pid) if pid else None
            file = app.bundleURL().lastPathComponent().removesuffix(".app") if app and app.bundleURL() else ""
            if app and wanted.lower() in (str(app.localizedName()).lower(), file.lower()):
                return str(app.localizedName())
            time.sleep(0.05)
        raise RuntimeError(f"{wanted} was started but isn't in front yet. Take a screenshot.")

    def glance(self) -> bytes | None:
        w, h = GLANCE
        squawl = self.mascot.window() if self.mascot else None  # everything below it, so it isn't in the picture
        which = Q.kCGWindowListOptionOnScreenBelowWindow if squawl else Q.kCGWindowListOptionOnScreenOnly
        shot = Q.CGWindowListCreateImage(Q.CGDisplayBounds(Q.CGMainDisplayID()), which, squawl or Q.kCGNullWindowID, Q.kCGWindowImageNominalResolution)
        if not shot:
            return None
        gray = bytearray(w * h)
        page = Q.CGBitmapContextCreate(gray, w, h, 8, w, Q.CGColorSpaceCreateDeviceGray(), Q.kCGImageAlphaNone)
        Q.CGContextSetInterpolationQuality(page, Q.kCGInterpolationMedium)
        Q.CGContextDrawImage(page, Q.CGRectMake(0, 0, w, h), shot)
        return bytes(gray).translate(NOT_ZERO)

    def _point(self, x: int, y: int) -> tuple[float, float]:
        return x / self._scale + self._left, y / self._scale + self._top

    def cursor_position(self) -> tuple[int, int]:
        p = Q.CGEventGetLocation(Q.CGEventCreate(None))
        return round((p.x - self._left) * self._scale), round((p.y - self._top) * self._scale)

    # ---- mouse ------------------------------------------------------------------------------------
    def _mouse(self, kind: int, button: int, at: tuple[float, float], flags: int = 0, clicks: int = 1) -> None:
        event = Q.CGEventCreateMouseEvent(self._source, kind, at, button)
        Q.CGEventSetFlags(event, flags)
        Q.CGEventSetIntegerValueField(event, Q.kCGMouseEventClickState, clicks)
        Q.CGEventPost(Q.kCGHIDEventTap, event)
        time.sleep(self.press_seconds)

    def _here(self) -> tuple[float, float]:
        p = Q.CGEventGetLocation(Q.CGEventCreate(None))
        return p.x, p.y

    def move(self, x: int, y: int) -> None:
        if self._held:  # macOS tells dragging apart from moving
            button, _, _, dragged = _BUTTONS[self._held]
            start, end = self._here(), self._point(x, y)
            for i in range(1, 9):  # in steps, since many apps ignore a single jump
                self._mouse(dragged, button, (start[0] + (end[0] - start[0]) * i / 8, start[1] + (end[1] - start[1]) * i / 8))
        else:
            self._mouse(Q.kCGEventMouseMoved, Q.kCGMouseButtonLeft, self._point(x, y))

    def click(self, button: str, count: int = 1, modifiers: list[str] | None = None) -> None:
        code, down, up, _ = _BUTTONS[button]
        flags = self._flags([_MOD_NAMES.get(m.lower(), m.lower()) for m in modifiers or []])
        at = self._here()
        for i in range(1, count + 1):
            self._mouse(down, code, at, flags, i)
            self._mouse(up, code, at, flags, i)

    def mouse_down(self, button: str = "left") -> None:
        code, down, _, _ = _BUTTONS[button]
        self._mouse(down, code, self._here())
        self._held = button

    def mouse_up(self, button: str = "left") -> None:
        code, _, up, _ = _BUTTONS[button]
        self._held = None
        self._mouse(up, code, self._here())

    def scroll(self, direction: str, amount: int, modifiers: list[str] | None = None) -> None:
        flags = self._flags([_MOD_NAMES.get(m.lower(), m.lower()) for m in modifiers or []])
        down, across = {"up": (3, 0), "down": (-3, 0), "left": (0, 3), "right": (0, -3)}[direction]  # about a wheel click
        for _ in range(amount):
            event = Q.CGEventCreateScrollWheelEvent(self._source, Q.kCGScrollEventUnitLine, 2, down, across)
            Q.CGEventSetFlags(event, flags)
            Q.CGEventPost(Q.kCGHIDEventTap, event)
            time.sleep(0.01)

    # ---- keyboard ---------------------------------------------------------------------------------
    @staticmethod
    def _flags(mods: list[str]) -> int:
        total = 0
        for m in mods:
            total |= _MODS[m][0]
        return total

    def _press(self, code: int, down: bool, flags: int = 0, text: str = "", rest: float = 0.004) -> None:
        event = Q.CGEventCreateKeyboardEvent(self._source, code, down)
        Q.CGEventSetFlags(event, flags)
        if text:
            Q.CGEventKeyboardSetUnicodeString(event, len(text.encode("utf-16-le")) // 2, text)
        Q.CGEventPost(Q.kCGHIDEventTap, event)
        time.sleep(rest)

    def type_text(self, text: str) -> None:
        for ch in text.replace("\r\n", "\n"):
            code = {"\n": 36, "\t": 48}.get(ch)
            for down in (True, False):  # the character itself, so the keyboard layout doesn't matter
                self._press(code if code is not None else 0, down, text="" if code is not None else ch, rest=0.002)

    def key(self, combo: str, repeat: int = 1) -> None:
        for _ in range(repeat):
            self.key_down(combo)
            self.key_up(combo)

    def key_down(self, combo: str) -> None:
        mods, key = parse(combo)
        for i, m in enumerate(mods):
            self._press(_MODS[m][1], True, self._flags(mods[:i + 1]))
        if key:
            self._press(_KEYS[key], True, self._flags(mods))

    def key_up(self, combo: str) -> None:
        mods, key = parse(combo)
        if key:
            self._press(_KEYS[key], False, self._flags(mods))
        for i in reversed(range(len(mods))):
            self._press(_MODS[mods[i]][1], False, self._flags(mods[:i]))

    def for_the_desktop(self, combo: str) -> bool:
        mods, key = parse(combo)
        return key is None or {*mods, key} in _DESKTOP

    def paste(self, text: str) -> bool:
        board = AppKit.NSPasteboard.generalPasteboard()
        yours = [{kind: item.dataForType_(kind) for kind in item.types()} for item in board.pasteboardItems() or []]
        board.clearContents()
        board.setString_forType_(text, AppKit.NSPasteboardTypeString)
        self.key("cmd+v")
        time.sleep(0.5)  # apps fetch the text after the key press
        items = []
        for kinds in yours:  # pictures and files too, not just text
            item = AppKit.NSPasteboardItem.alloc().init()
            for kind, content in kinds.items():
                if content is not None:
                    item.setData_forType_(content, kind)
            items.append(item)
        board.clearContents()
        if items:
            board.writeObjects_(items)
        return True

    # ---- windows, and sharing the computer with you --------------------------------------------------
    @staticmethod
    def _windows() -> list[tuple[int, int, object]]:
        """App windows, front to back, as (process, number, bounds). Layer 0 is ordinary ones and up to
        19 are floating panels and dialogs. The Dock, menu bar and menus are above that."""
        found = Q.CGWindowListCopyWindowInfo(Q.kCGWindowListOptionOnScreenOnly | Q.kCGWindowListExcludeDesktopElements, Q.kCGNullWindowID) or []
        return [(w["kCGWindowOwnerPID"], w["kCGWindowNumber"], w["kCGWindowBounds"]) for w in found
                if 0 <= w["kCGWindowLayer"] < 20 and w["kCGWindowOwnerPID"] != os.getpid()]

    @staticmethod
    def _focused_process() -> int | None:
        """The app that gets key presses. Spotlight counts, though it has no ordinary window."""
        error, app = AX.AXUIElementCopyAttributeValue(AX.AXUIElementCreateSystemWide(), AX.kAXFocusedApplicationAttribute, None)
        if error or app is None:
            return None
        error, pid = AX.AXUIElementGetPid(app, None)
        return None if error else pid

    def active_window(self) -> str | None:
        pid = self._focused_process()
        # None rather than a guess: the window behind Spotlight isn't the one being used.
        return next((f"{p}:{n}" for p, n, _ in self._windows() if p == pid), None)

    def activate(self, window: str) -> None:
        pid = int(window.split(":")[0])
        AX.AXUIElementSetAttributeValue(AX.AXUIElementCreateApplication(pid), AX.kAXFrontmostAttribute, True)
        for _ in range(20):
            if self._focused_process() == pid:
                return
            time.sleep(0.05)

    def typing_goes_to(self, window: str) -> bool:
        pid, number = map(int, window.split(":"))
        if self._focused_process() not in (pid, None):
            return False
        return next((n for p, n, _ in self._windows() if p == pid), None) == number

    def covers(self, window: str, x: int, y: int) -> bool:
        pid, number = map(int, window.split(":"))
        px, py = self._point(x, y)
        # Ask what's really there. The window list alone would say "Dock": it has an invisible
        # window over the whole screen.
        error, element = AX.AXUIElementCopyElementAtPosition(AX.AXUIElementCreateSystemWide(), px, py, None)
        if not error and element is not None:
            error, owner = AX.AXUIElementGetPid(element, None)
            # Squawl's own overlay lets clicks through, so it doesn't count as what's there.
            if not error and owner not in (pid, os.getpid()):
                return False
        inside = (n for p, n, b in self._windows() if b["X"] <= px < b["X"] + b["Width"] and b["Y"] <= py < b["Y"] + b["Height"])
        return next(inside, None) == number

    def idle_seconds(self) -> float | None:
        return Q.CGEventSourceSecondsSinceLastEventType(Q.kCGEventSourceStateHIDSystemState, 0xFFFFFFFF)


class HotKeys(threading.Thread):
    """Notices shortcuts from any app by looking at which keys are down, 50 times a second.
    It never sees what you type, and needs no extra permission."""

    EITHER = {59: 62, 58: 61, 55: 54, 56: 60}  # left-hand modifier -> its right-hand twin

    def __init__(self, keys: dict[str, Callable[[], None]], state: int = Q.kCGEventSourceStateHIDSystemState,
                 pressed: Callable[[int], bool] | None = None) -> None:
        super().__init__(daemon=True)
        self._pressed = pressed or (lambda code: Q.CGEventSourceKeyState(state, code))
        self._keys = []
        for combo, action in keys.items():
            mods, key = parse(combo.replace("<", "").replace(">", ""))  # "<ctrl>+<alt>+x", as in squawl.hotkeys
            self._keys.append(([_MODS[m][1] for m in mods] + ([_KEYS[key]] if key else []), action))
        self._down = [False] * len(self._keys)
        self._done = threading.Event()

    def check(self) -> None:
        for i, (codes, action) in enumerate(self._keys):
            now = all(self._pressed(c) or (c in self.EITHER and self._pressed(self.EITHER[c])) for c in codes)
            if now and not self._down[i]:
                try:
                    action()
                except Exception as exc:  # the stop key must keep working
                    print(f"squawl: a shortcut failed: {exc}", file=sys.stderr)
            self._down[i] = now

    def run(self) -> None:
        while not self._done.wait(0.02):
            self.check()

    def stop(self) -> None:
        self._done.set()
