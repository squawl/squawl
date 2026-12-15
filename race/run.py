"""Run the race: set up each task, hand it over, and time how long until the result is right.

    python race/run.py squawl                      see race/README.md for the rules
    python race/run.py skydive --note "ChatGPT Pro, Fastest"
"""

from __future__ import annotations

import argparse
import contextlib
import json
import platform
import re
import select
import shutil
import signal
import statistics
import subprocess
import sys
import threading
import time
import webbrowser
from datetime import datetime, timezone
from functools import partial
from http.server import SimpleHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path

sys.path.insert(0, str(Path(__file__).parent))
from tasks import LONGER, SITE, TASKS, Task, dark, set_dark  # noqa: E402

HERE = Path(__file__).parent
MAC = platform.system() == "Darwin"
MARK = ".made-by-the-squawl-race"
PRICE = {"in": 4.0, "cached": 0.2, "written": 5.0, "out": 20.0}  # dollars per million tokens, claude-opus-5-5, December 2026


class Pages(SimpleHTTPRequestHandler):
    """The practice pages. They report what was done on them to /did/<what>."""

    web: dict = {}

    def do_POST(self) -> None:
        what = self.path.removeprefix("/did/")
        value = json.loads(self.rfile.read(int(self.headers["Content-Length"])))
        if what.endswith("+"):  # every try counts, so a wrong answer can't be taken back
            self.web.setdefault(what[:-1], []).append(value)
        else:
            self.web[what] = value
        self.send_response(204)
        self.end_headers()

    def end_headers(self) -> None:
        self.send_header("Cache-Control", "no-store")
        super().end_headers()

    def log_message(self, *args) -> None: ...


def fresh(folder: Path) -> None:
    if folder.exists():
        if not (folder / MARK).exists():
            raise SystemExit(f"{folder} isn't from the race, so I won't touch it. Move it away first.")
        shutil.rmtree(folder)
    folder.mkdir(parents=True)
    (folder / MARK).touch()


def script(text: str) -> str:
    return subprocess.run(["osascript", "-e", text], capture_output=True, text=True, timeout=60).stdout.strip()


class Windows:
    """Puts the screen back after every try, so nobody starts with what the last try left open.

    It closes everything in TextEdit, Preview and Finder without saving (asked about once, at the start).
    Elsewhere it only closes what wasn't there before the race: the practice pages, new terminals and
    System Settings."""

    BROWSERS = ("Google Chrome", "Safari")
    TERMINALS = 'tell application "Terminal" to get id of every window'

    def __init__(self) -> None:
        self.mine = set()
        self.settings = True
        if MAC:
            self.mine = set(script(f'if application "Terminal" is running then {self.TERMINALS}').split(", "))
            self.settings = script('application "System Settings" is running') == "true"

    def tidy(self) -> None:
        if not MAC:
            return
        for app, close in (("TextEdit", "every document saving no"), ("Preview", "every window"), ("Finder", "every window")):
            script(f'if application "{app}" is running then tell application "{app}" to close {close}')
        for app in self.BROWSERS:
            script(f'if application "{app}" is running then tell application "{app}" to close (every tab of every window whose URL starts with "{SITE}")')
        if not self.settings:
            script('if application "System Settings" is running then tell application "System Settings" to quit')
        now = script(f'if application "Terminal" is running then {self.TERMINALS}').split(", ")
        for window in set(now) - self.mine - {""}:  # not if something is still running in it
            script(f'tell application "Terminal" to if not (busy of selected tab of window id {int(window)}) then close window id {int(window)}')


def opened(task: Task, folder: Path) -> None:
    if task.opens:
        webbrowser.open(f"{SITE}/{task.opens}")
    elif any(p.name != MARK for p in folder.iterdir()):
        subprocess.run(["open" if MAC else "xdg-open", str(folder)], capture_output=True)
    time.sleep(3)  # the same head start for everyone's windows


def key() -> str:
    """A key pressed in this terminal, if any."""
    if not sys.stdin.isatty() or not select.select([sys.stdin], [], [], 0)[0]:
        return ""
    return sys.stdin.read(1).lower()


@contextlib.contextmanager
def single_keys():
    if not sys.stdin.isatty():
        yield
        return
    import termios
    import tty

    before = termios.tcgetattr(sys.stdin)
    tty.setcbreak(sys.stdin)
    try:
        yield
    finally:
        termios.tcsetattr(sys.stdin, termios.TCSADRAIN, before)


class HandOver:
    """Gets Skydive ready for a task and notices when it starts.

    Simulated key presses didn't reach Skydive's text box, even with Skydive in front. We don't know why. So the script
    opens it, mutes it and fills in the text, and a person presses Return. The clock starts when Skydive
    takes the text. What it's showing is read through Accessibility, the interface screen readers use."""

    SETTLE = 30  # at most this many seconds to finish up after the result is right

    def __init__(self) -> None:
        from squawl.backends import detect
        from squawl.backends.macos import HotKeys

        self.mac = detect()
        self.pressed: list[str] = []
        self.log: Path | None = None
        self._last, self._changed = "", time.monotonic()
        # From any app, so nobody has to click away from what Skydive is doing.
        HotKeys({"<ctrl>+<alt>+h": lambda: self.pressed.append("h"), "<ctrl>+<alt>+d": lambda: self.pressed.append("d"),
                 "<ctrl>+<alt>+g": lambda: self.pressed.append("x"), "<ctrl>+<alt>+r": lambda: self.pressed.append("r")}).start()

    # ---- what Skydive is showing --------------------------------------------------------------------
    def parts(self) -> list[tuple[object, str, str, str]]:
        """(element, role, name, value) of everything in its windows. Empty when it's closed."""
        import AppKit
        import ApplicationServices as AX

        def get(e, what):
            error, value = AX.AXUIElementCopyAttributeValue(e, what, None)
            return None if error else value

        def walk(e, depth=0):
            role = get(e, "AXRole") or ""
            found.append((e, role, get(e, "AXDescription") or get(e, "AXTitle") or "", str(get(e, "AXValue") or "")))
            for child in (get(e, "AXChildren") or []) if depth < 12 else []:
                walk(child, depth + 1)

        found: list = []
        for app in AppKit.NSRunningApplication.runningApplicationsWithBundleIdentifier_("com.openai.sky.dive"):
            for window in get(AX.AXUIElementCreateApplication(app.processIdentifier()), "AXWindows") or []:
                walk(window)
        return found

    def find(self, role: str, name: str):
        return next((p for p in self.parts() if p[1] == role and name.lower() in p[2].lower()), None)

    def note(self) -> None:
        """Write down what it shows, whenever that changes."""
        now = " | ".join(f"{name}: {value}".strip(": ") for _, role, name, value in self.parts() if role in ("AXStaticText", "AXButton") and (name or value))
        if self.log and now != self._last:
            with self.log.open("a") as f:
                f.write(f"{time.strftime('%H:%M:%S')}  {now}\n")
            self._last, self._changed = now, time.monotonic()

    def wait(self, role: str, name: str, seconds: float):
        until = time.monotonic() + seconds
        while time.monotonic() < until:
            if part := self.find(role, name):
                return part
            time.sleep(0.2)
        return None

    # ---- doing things ----------------------------------------------------------------------------------
    def ready(self) -> None:
        """Open, with an empty text box and the microphone off."""
        import ApplicationServices as AX

        if not self.find("AXTextArea", ""):  # the shortcut also closes it, so only when it's closed
            self.mac.key("ctrl+space")
        box = self.wait("AXTextArea", "", 8)
        if not box:
            raise SystemExit("Skydive didn't open with Control+Space, so it never got the task. This try doesn't count.")
        mic = self.wait("AXButton", "Mute microphone", 6)
        if mic and mic[3].lower() == "listening":
            AX.AXUIElementPerformAction(mic[0], "AXPress")
            time.sleep(0.5)

    def typed(self) -> str:
        box = self.find("AXTextArea", "")
        return box[3] if box else ""

    def until(self, true, seconds: float) -> bool:
        end = time.monotonic() + seconds
        while time.monotonic() < end:
            if true():
                return True
            time.sleep(0.1)
        return False

    def send(self, text: str) -> None:
        import ApplicationServices as AX

        self.ready()
        AX.AXUIElementSetAttributeValue(self.find("AXTextArea", "")[0], "AXValue", text)
        if not self.until(lambda: self.typed().strip() == text, 3):
            raise SystemExit("The task didn't arrive in Skydive's text box. This try doesn't count.")
        subprocess.Popen(["afplay", "/System/Library/Sounds/Glass.aiff"])
        print("\n  >>> YOUR TURN: click in Skydive's box and press Return. <<<\n", flush=True)
        if not self.until(lambda: text[:40] not in self.typed(), 300):
            raise SystemExit("Nobody pressed Return for five minutes, so I stopped. What's done is saved.")

    def busy(self) -> bool:
        """It sometimes shows a short name for the task while it works. Otherwise, go by when its window last changed."""
        return time.monotonic() - self._changed < 5 or any(role == "AXStaticText" and value not in ("", "Control computer", "Talk or type") for _, role, _, value in self.parts())

    def went_quiet(self) -> None:
        subprocess.Popen(["afplay", "/System/Library/Sounds/Basso.aiff"])
        print("  Nothing has changed for a while. If it's still working, leave it. Control+Option+G = it gave up, count a miss."
              "\n  Control+Option+R = something disturbed it (you touched the mouse, a pop-up came up), do this one again.", flush=True)

    def cheer(self, seconds: float) -> None:
        subprocess.Popen(["afplay", "/System/Library/Sounds/Hero.aiff"])
        print(f"  Right after {seconds} s. Letting it finish up...", flush=True)

    def key(self) -> str:
        self.note()
        return self.pressed.pop(0) if self.pressed else ""

    def stop(self) -> None:
        """Press its own Stop button. The next task opens it again if needed."""
        import ApplicationServices as AX

        if button := self.find("AXButton", "Stop Skydive"):
            AX.AXUIElementPerformAction(button[0], "AXPress")
        time.sleep(2)


def attempt(task: Task, who: str, folder: Path, limit: float, squawl: list[str], log: Path, hands: HandOver | None = None) -> dict:
    Pages.web.clear()
    fresh(folder)
    task.setup(folder)
    opened(task, folder)
    right = lambda: bool(task.right(folder, Pages.web))  # noqa: E731
    if right():
        raise SystemExit(f"{task.name}: already right before anyone started. That's a bug in the race.")
    result = {"task": task.name, "solved": False, "seconds": None, "helped": 0, "finished": None}
    if who == "squawl":
        out = log.open("w")
        agent = subprocess.Popen([*squawl, "--auto", "--timings", task.say], stdout=out, stderr=subprocess.STDOUT)
        started, over, keys = time.monotonic(), lambda pressed: agent.poll() is not None, contextlib.nullcontext()
    else:
        print(f"\n  Give {who} exactly this:\n\n    {task.say}\n")
        if hands:  # the text is already in Skydive's box
            hands.pressed.clear()
            hands.log = log
            log.write_text("")
            hands.send(task.say)
            print("  Hands off until the next sound. Control+Option+H = I had to allow or help   +G = it gave up   +R = redo this one", flush=True)
            quiet, told = 0, False
        else:
            if MAC:
                subprocess.run(["pbcopy"], input=task.say.encode())
                print("  It's on your clipboard.")
            input("  Press Enter here at the moment you send it. ")
            print("  h = I had to help or allow something   d = it says it's done   x = it gave up")
        started, over, keys = time.monotonic(), lambda pressed: pressed in ("d", "x"), single_keys()
    with keys:
        while (now := time.monotonic() - started) < limit:
            pressed = "" if who == "squawl" else hands.key() if hands else key()
            result["helped"] += pressed == "h"
            if result["seconds"] is None and right():
                result["seconds"] = round(now, 1)
                limit = min(limit, now + (hands.SETTLE if hands else 90))  # it may still be checking its work
                if hands:
                    hands.cheer(result["seconds"])
                    quiet = 0
            elif hands and result["seconds"] is not None:
                quiet = 0 if hands.busy() else quiet + 1
                if quiet >= 8:  # nothing going on for about four seconds
                    result["finished"] = round(now, 1)
                    break
            elif hands and now > 10:
                quiet = 0 if hands.busy() else quiet + 1
                if quiet >= 40 and not told:  # about twenty seconds of nothing
                    hands.went_quiet()
                    told = True
            if pressed == "r":
                hands.stop()
                return {"redo": True}
            if over(pressed):
                result["finished"] = round(now, 1)
                break
            time.sleep(0.5)
    if hands:
        hands.stop()
    time.sleep(1)
    if result["seconds"] is None and right():
        result["seconds"] = result["finished"] or round(limit, 1)
    if who == "squawl":
        if agent.poll() is None:
            agent.send_signal(signal.SIGINT)
            with contextlib.suppress(subprocess.TimeoutExpired):
                agent.wait(10)
            agent.kill()
        out.close()
        said = log.read_text(errors="replace")
        if m := re.search(r"total: (\d+) calls, (\d+) in, (\d+) cached, (\d+) written, (\d+) out", said):
            calls, *tokens = map(int, m.groups())
            result |= {"calls": calls, "dollars": round(sum(n * PRICE[k] for n, k in zip(tokens, ("in", "cached", "written", "out"))) / 1e6, 4)}
    result["solved"] = result["seconds"] is not None and right()  # and it must still be right at the end
    if not result["solved"]:
        result["seconds"] = None
    return result


def main() -> int:
    p = argparse.ArgumentParser(description="Twelve everyday tasks, timed until the result is right.")
    p.add_argument("who", help="squawl, or the name of another agent you'll hand the tasks to yourself")
    p.add_argument("--only", default="", help="part of a task's name")
    p.add_argument("--longer", action="store_true", help="the four longer tasks instead of the twelve")
    p.add_argument("--tries", type=int, default=3)
    p.add_argument("--limit", type=float, default=600, help="seconds per try")
    p.add_argument("--note", default="", help="plan, speed setting and version, for the results file")
    p.add_argument("--fastest", action="store_true", help="the second run, see the rules. Squawl's settings are set for you, Skydive's aren't")
    p.add_argument("--hand-over", action="store_true", help="fill in Skydive's text box for you. You press Return, and the clock starts by itself")
    p.add_argument("--resume", default="", help="a results file to carry on with")
    p.add_argument("--yes", action="store_true", help="don't ask before closing windows")
    args = p.parse_args()
    who = args.who.lower()
    squawl = [str(Path(sys.executable).with_name("squawl"))]
    if args.fastest and who == "squawl":
        squawl += ["--fast", "--pace", "fast"]
        args.note = args.note or "fastest settings: --fast --pace fast"
    tasks = [t for t in (LONGER if args.longer else TASKS) if args.only in t.name and (MAC or not t.mac_only)]
    if not tasks:
        return p.error("no such task")
    print(f"{len(tasks)} tasks, {args.tries} tries each, at most {args.limit / 60:g} minutes per try.")
    print("Close your own windows first. TextEdit, Preview and Finder windows are closed without saving between tries.\n"
          "Anything else it or an agent opens is closed again too.")
    if who == "skydive":
        print(f"In ChatGPT's settings, Skydive's Action speed must be on {'Fast' if args.fastest else 'Balanced'}, and its microphone muted.")
        args.note = " | ".join(filter(None, [args.note, f"Action speed {'Fast' if args.fastest else 'Balanced'}"]))
    if not args.yes and input("Ready? [y/N] ").strip().lower() != "y":
        return 1
    hands = HandOver() if args.hand_over else None
    folder = Path.home() / "Desktop" / "Race"
    server = ThreadingHTTPServer(("127.0.0.1", 8123), partial(Pages, directory=str(HERE / "site")))
    threading.Thread(target=server.serve_forever, daemon=True).start()
    from squawl.backends import detect

    if detect().locked():
        return p.error("the screen is locked, so nobody could do anything. Unlock it first")
    was_dark, now = dark(), datetime.now(timezone.utc)
    windows = Windows()
    version = subprocess.run([squawl[0], "--version"], capture_output=True, text=True).stdout.strip() if who == "squawl" else ""
    label = who + ("-fastest" if args.fastest else "")
    out = HERE / "results" / f"{label}-{now:%Y%m%d-%H%M%S}.json"
    logs = HERE / "logs"
    out.parent.mkdir(exist_ok=True)
    logs.mkdir(exist_ok=True)
    chip = subprocess.run(["sysctl", "-n", "machdep.cpu.brand_string"], capture_output=True, text=True).stdout.strip() if MAC else platform.processor()
    record = {"who": label, "version": version, "note": args.note, "date": f"{now:%Y-%m-%d}", "system": f"macOS {platform.mac_ver()[0]}" if MAC else platform.platform(),
              "chip": chip, "limit": args.limit, "tries": []}
    if args.resume:
        out = Path(args.resume).resolve()
        record = json.loads(out.read_text())
        if record["who"] != label:
            return p.error(f"that file is from {record['who']}")
    try:
        for n in range(1, args.tries + 1):  # a full round at a time, so a slow hour hits every task alike
            for task in tasks:
                windows.tidy()
                print(f"\n{task.name}, try {n}...", flush=True)
                if any(t["task"] == task.name and t["try"] == n for t in record["tries"]):
                    continue  # already done before --resume
                redone = 0
                while (r := attempt(task, who, folder, args.limit, squawl, logs / f"{label}-{task.name}-{n}.txt", hands)).get("redo"):
                    redone += 1
                    print("  Doing that one again.", flush=True)
                    windows.tidy()
                if redone:  # published with the result, so nobody has to take our word for it
                    r["redone"] = redone
                if args.fastest and "dollars" in r:
                    r["dollars"] = round(r["dollars"] * 2, 4)  # fast mode's price
                record["tries"].append({"try": n, **r})
                out.write_text(json.dumps(record, indent=1) + "\n")
                print(f"  {'solved in ' + str(r['seconds']) + ' s' if r['solved'] else 'missed'}"
                      + (f", helped {r['helped']} times" if r["helped"] else "") + (f", ${r['dollars']:.2f}" if "dollars" in r else ""))
    except KeyboardInterrupt:
        print("\nStopped early. What's done is saved.")
    finally:
        windows.tidy()
        if MAC and dark() != was_dark:
            set_dark(was_dark)
        server.shutdown()
        if folder.exists() and (folder / MARK).exists():
            shutil.rmtree(folder)
    done = record["tries"]
    solved = [r["seconds"] for r in done if r["solved"]]
    print(f"\n{label}: solved {len(solved)} of {len(done)}" + (f", middle time {statistics.median(solved):.1f} s" if solved else "")
          + (f", about ${sum(r.get('dollars', 0) for r in done):.2f} in all" if who == "squawl" else ""))
    print(f"Saved {out}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
