"""Linux X11 backend: screenshots with mss, the mouse through one open X connection,
keys and windows with xdotool."""

from __future__ import annotations

import ctypes
import os
import re
import shutil
import subprocess
import threading
import time
from pathlib import Path

import mss
from PIL import Image
from Xlib import X, display, error
from Xlib.ext import xtest

from .base import GLANCE, NOT_ZERO, Backend, Element

_BUTTONS = {"left": 1, "middle": 2, "right": 3}
_SCROLL = {"up": 4, "down": 5, "left": 6, "right": 7}
# Model modifier names -> xdotool key names.
_MODS = {"ctrl": "ctrl", "shift": "shift", "alt": "alt", "super": "super", "cmd": "super", "meta": "super"}


def _xdo(*args: str) -> str:
    result = subprocess.run(["xdotool", *args], check=True, capture_output=True, text=True, timeout=30)
    return result.stdout


def _clip(*args: str, selection: str = "clipboard", text: str | None = None) -> str | None:
    """Read the clipboard, or write `text` to it. None if it holds no text."""
    cmd = ["xclip", "-selection", selection, *args]
    try:
        if text is not None:  # xclip stays behind to serve the text, so don't wait on its output
            subprocess.run(cmd, input=text.encode(), stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL, timeout=5)
            return ""
        done = subprocess.run(cmd, capture_output=True, timeout=5)
    except subprocess.TimeoutExpired:
        return None
    return done.stdout.decode(errors="replace") if done.returncode == 0 else None


def _mod_keys(modifiers: list[str] | None) -> list[str]:
    return [_MODS.get(m.lower(), m) for m in (modifiers or [])]


class _IdleInfo(ctypes.Structure):
    _fields_ = [("window", ctypes.c_ulong), ("state", ctypes.c_int), ("kind", ctypes.c_int),
                ("til_or_since", ctypes.c_ulong), ("idle", ctypes.c_ulong), ("event_mask", ctypes.c_ulong)]


class _Idle:
    """Time since the last keyboard or mouse input, from the X screensaver extension."""

    def __init__(self) -> None:
        x11, xss = ctypes.cdll.LoadLibrary("libX11.so.6"), ctypes.cdll.LoadLibrary("libXss.so.1")
        x11.XOpenDisplay.restype = ctypes.c_void_p
        x11.XDefaultRootWindow.argtypes, x11.XDefaultRootWindow.restype = [ctypes.c_void_p], ctypes.c_ulong
        xss.XScreenSaverAllocInfo.restype = ctypes.POINTER(_IdleInfo)
        xss.XScreenSaverQueryInfo.argtypes = [ctypes.c_void_p, ctypes.c_ulong, ctypes.POINTER(_IdleInfo)]
        self._display = x11.XOpenDisplay(None)
        if not self._display:
            raise OSError("can't open the X display")
        self._root, self._info, self._query = x11.XDefaultRootWindow(self._display), xss.XScreenSaverAllocInfo(), xss.XScreenSaverQueryInfo

    def seconds(self) -> float:
        self._query(self._display, self._root, self._info)
        return self._info.contents.idle / 1000


# App categories too broad to say that two apps do the same job.
BROAD = {"GNOME", "GTK", "KDE", "Qt", "Network", "Utility", "Office", "Graphics", "System", "Settings", "Application", "Core", "AudioVideo", "Development", "X-GNOME-Utilities"}


class X11Backend(Backend):
    name = "linux-x11"
    system = "Linux"

    def __init__(self) -> None:
        if shutil.which("xdotool") is None:
            raise RuntimeError("xdotool not found. Install it (e.g. `sudo apt install xdotool`).")
        if os.environ.get("SQUAWL_OWN_DESKTOP"):
            self.system = "Linux, and you're on an empty desktop of your own. The screen is black until you open an app"
        self._sct = mss.MSS() if hasattr(mss, "MSS") else mss.mss()
        self._x = display.Display()
        self._atspi, self._words = None, threading.Lock()
        self._session: str | None = None  # what systemd calls your desktop session
        # monitors[0] is the union of all screens; monitors[1] is the primary one.
        self._monitor = self._sct.monitors[1]
        try:
            self._idle: _Idle | None = _Idle()
        except OSError:  # no libXss: Squawl just won't wait for you
            self._idle = None

    def screen_size(self) -> tuple[int, int]:
        return self._monitor["width"], self._monitor["height"]

    def screenshot(self) -> Image.Image:
        shot = self._sct.grab(self._monitor)
        return Image.frombytes("RGB", shot.size, shot.bgra, "raw", "BGRX")

    def locked(self) -> bool:
        if os.environ.get("SQUAWL_OWN_DESKTOP"):  # its own is never locked, whatever yours is
            return False

        def ask(*what: str) -> str:
            return subprocess.run(["loginctl", *what, "--value"], capture_output=True, text=True, timeout=2).stdout.strip()

        try:
            if self._session is None:  # the one with the screen, which isn't always the one this terminal is in
                self._session = ask("show-user", str(os.getuid()), "-p", "Display")
            return bool(self._session) and ask("show-session", self._session, "-p", "LockedHint") == "yes"
        except (OSError, subprocess.TimeoutExpired):
            return False

    def elements(self) -> list[Element] | None:
        with self._words:  # it's one connection, and Squawl reads ahead while the model thinks
            try:
                if self._atspi is None:
                    from .atspi import Atspi

                    self._atspi = Atspi()
                window = self.active_window()
                place = dict(line.split("=") for line in _xdo("getwindowgeometry", "--shell", window).split()) if window else {}
                if not place:
                    return None
                left, top = int(place["X"]), int(place["Y"])
                found = self._atspi.elements(int(_xdo("getwindowpid", window)), (left, top, left + int(place["WIDTH"]), top + int(place["HEIGHT"])))
            except Exception:  # no service, no library, or an app that doesn't take part: Squawl still has its eyes
                return None
        ox, oy = self._monitor["left"], self._monitor["top"]
        return found and [e._replace(box=(e.box[0] - ox, e.box[1] - oy, e.box[2] - ox, e.box[3] - oy)) for e in found]

    def unchanged(self, element: Element) -> bool:
        ox, oy = self._monitor["left"], self._monitor["top"]
        box = element.box
        with self._words:
            try:
                return self._atspi.unchanged(element._replace(box=(box[0] + ox, box[1] + oy, box[2] + ox, box[3] + oy)))
            except Exception:
                return False

    def open_app(self, name: str) -> str | None:
        wanted, found, snaps, kinds = name.strip().lower(), {}, set(), {}
        own = os.environ.get("SQUAWL_OWN_DESKTOP")
        for base in (os.environ.get("XDG_DATA_HOME") or os.path.expanduser("~/.local/share"), *(os.environ.get("XDG_DATA_DIRS") or "/usr/local/share:/usr/share").split(":"), "/var/lib/snapd/desktop"):
            for file in Path(base, "applications").glob("*.desktop"):
                entry = file.read_text(errors="replace").split("\n[", 1)[0]  # the app itself, not its extra actions
                title = re.search(r"^Name=(.+)$", entry, re.M)
                if title and not re.search(r"^(NoDisplay|Hidden)=true", entry, re.M):
                    kind = re.search(r"^Categories=(.+)$", entry, re.M)
                    kinds[title[1].strip().lower()] = set(kind[1].strip(" ;").split(";")) - BROAD if kind else set()
                    if own and "snapd" in base:  # snaps only start from a login session
                        snaps.add(title[1].strip().lower())
                        continue
                    found.setdefault(title[1].strip().lower(), (title[1].strip(), file.name))
        title, file = found.get(wanted) or next((found[n] for n in sorted(found, key=len) if wanted and wanted in n.split()), (None, None))
        if not title:
            if snap := next((s for s in sorted(snaps, key=len) if wanted == s or wanted in s.split()), None):
                alike = [found[n][0] for n in sorted(found) if kinds[n] & kinds[snap]][:3]
                raise RuntimeError(f"{name} is installed as a snap, and those can't start on Squawl's own desktop. "
                                   + (f"These do the same and can: {', '.join(alike)}." if alike else "Use another app."))
            return None
        before = self.active_window()
        subprocess.Popen(["gtk-launch", file], stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL, start_new_session=True)
        for _ in range(60):  # up to three seconds
            if (now := self.active_window()) and now != before:
                return title
            time.sleep(0.05)
        raise RuntimeError(f"{title} was started but isn't in front yet. Take a screenshot.")

    def glance(self, size: tuple[int, int] = GLANCE) -> bytes | None:
        small = self.screenshot().convert("L").resize(size, Image.BOX)
        look = Image.frombytes("L", size, small.tobytes().translate(NOT_ZERO))
        sx, sy = size[0] / self._monitor["width"], size[1] / self._monitor["height"]
        for left, top, right, bottom in self.mascot.areas() if self.mascot else []:
            # A little extra all around: it moves between its answer and this picture.
            look.paste(0, (max(0, int(left * sx) - 2), max(0, int(top * sy) - 2), int(right * sx) + 3, int(bottom * sy) + 3))
        return look.tobytes()

    def _send(self, event: int, detail: int = 0, **where: int) -> None:
        xtest.fake_input(self._x, event, detail, **where)
        self._x.sync()
        time.sleep(self.press_seconds)

    def move(self, x: int, y: int) -> None:
        self._send(X.MotionNotify, x=x + self._monitor["left"], y=y + self._monitor["top"])

    def _press(self, button: int, count: int, modifiers: list[str] | None, gap: float) -> None:
        mods = _mod_keys(modifiers)
        for m in mods:
            _xdo("keydown", m)
        try:
            for i in range(count):
                if i:
                    time.sleep(gap)
                self._send(X.ButtonPress, button)
                self._send(X.ButtonRelease, button)
        finally:
            for m in reversed(mods):
                _xdo("keyup", m)

    def click(self, button: str, count: int = 1, modifiers: list[str] | None = None) -> None:
        self._press(_BUTTONS[button], count, modifiers, 0.05)

    def mouse_down(self, button: str = "left") -> None:
        self._send(X.ButtonPress, _BUTTONS[button])

    def mouse_up(self, button: str = "left") -> None:
        self._send(X.ButtonRelease, _BUTTONS[button])

    def cursor_position(self) -> tuple[int, int]:
        out = _xdo("getmouselocation", "--shell")
        values = dict(line.split("=", 1) for line in out.splitlines() if "=" in line)
        return int(values["X"]) - self._monitor["left"], int(values["Y"]) - self._monitor["top"]

    def scroll(self, direction: str, amount: int, modifiers: list[str] | None = None) -> None:
        self._press(_SCROLL[direction], amount, modifiers, 0.01)

    def type_text(self, text: str) -> None:
        _xdo("type", "--clearmodifiers", "--delay", "4", "--", text)

    def key(self, combo: str, repeat: int = 1) -> None:
        _xdo("key", "--clearmodifiers", "--repeat", str(repeat), "--", self._combo(combo))

    def key_down(self, combo: str) -> None:
        _xdo("keydown", "--", self._combo(combo))

    def key_up(self, combo: str) -> None:
        _xdo("keyup", "--", self._combo(combo))

    def paste(self, text: str) -> bool:
        """Shift+Insert pastes in terminals (the "primary" selection) and in other apps
        (the clipboard), so fill both, then put your clipboard back."""
        if shutil.which("xclip") is None:
            return False
        self.clipboard_is_back()
        kinds = _clip("-o", "-t", "TARGETS") or ""
        yours = _clip("-o")
        if kinds and yours is None:
            return False  # an image or files: can't be put back, so leave it alone
        for selection in ("primary", "clipboard"):
            _clip("-i", selection=selection, text=text)
        time.sleep(0.1)
        _xdo("key", "--clearmodifiers", "shift+Insert")
        self._put_back_soon(lambda: _clip("-o") == text and _clip("-i", text=yours or ""))  # unless something else was copied since
        return True

    def active_window(self) -> str | None:
        try:
            return _xdo("getactivewindow").strip() or None
        except (subprocess.CalledProcessError, subprocess.TimeoutExpired):
            return None

    def windows(self) -> set[str] | None:
        try:
            listed = self._x.screen().root.get_full_property(self._x.get_atom("_NET_CLIENT_LIST"), X.AnyPropertyType)
        except error.XError:
            return None
        return {str(w) for w in listed.value} if listed else None  # None: there's no window manager

    def front(self) -> list[tuple[int, int, int, int]] | None:
        try:
            frame = self._x.create_resource_object("window", self._top(int(self.active_window() or "")))
            box = frame.get_geometry()
        except (error.XError, ValueError):
            return None
        x, y = box.x - self._monitor["left"], box.y - self._monitor["top"]
        return [(x, y, x + box.width, y + box.height)]

    def activate(self, window: str) -> None:
        # No --sync: it waits forever when the window manager declines. Check for up to a second,
        # then fall back to plain keyboard focus, which no window manager refuses.
        try:
            _xdo("windowactivate", window)
            for _ in range(20):
                if self.active_window() == window:
                    return
                time.sleep(0.05)
            _xdo("windowfocus", window)
        except (subprocess.CalledProcessError, subprocess.TimeoutExpired):
            pass

    def _top(self, window: int) -> int:
        """The window as the desktop sees it, with its frame: the one directly under the root."""
        w = self._x.create_resource_object("window", window)
        while True:
            tree = w.query_tree()
            if not tree.parent or tree.parent == tree.root:
                return w.id
            w = tree.parent

    def _grabbed(self) -> bool:
        """Does a menu or the desktop itself (app launcher, window switcher) have the keyboard?"""
        root = self._x.screen().root
        if root.grab_keyboard(False, X.GrabModeAsync, X.GrabModeAsync, X.CurrentTime) != X.GrabSuccess:
            return True
        self._x.ungrab_keyboard(X.CurrentTime)
        self._x.sync()
        return False

    def typing_goes_to(self, window: str) -> bool:
        try:
            focus = getattr(self._x.get_input_focus().focus, "id", 0)
            return bool(focus) and self._top(focus) == self._top(int(window)) and not self._grabbed()
        except (error.XError, ValueError):
            return False

    def covers(self, window: str, x: int, y: int) -> bool:
        try:
            root = self._x.screen().root
            at = root.translate_coords(root, x + self._monitor["left"], y + self._monitor["top"]).child
            return bool(at) and at.id == self._top(int(window)) and not self._grabbed()
        except (error.XError, ValueError):
            return False

    def idle_seconds(self) -> float | None:
        return self._idle.seconds() if self._idle else None

    @staticmethod
    def _combo(combo: str) -> str:
        return "+".join(_MODS.get(part.lower(), part) for part in combo.split("+"))
