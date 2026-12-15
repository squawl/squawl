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
from tasks import SITE, TASKS, Task, dark, set_dark  # noqa: E402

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


def tidy_windows() -> None:
    """Close what the last try left open. Asked about once, at the start."""
    if MAC:
        for app, close in (("TextEdit", "every document saving no"), ("Preview", "every window"), ("Finder", "every window")):
            subprocess.run(["osascript", "-e", f'if application "{app}" is running then tell application "{app}" to close {close}'],
                           capture_output=True, timeout=60)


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
    """Gives Skydive a task the way a person would: its shortcut, paste, Return.
    The shortcut is Control+Space unless you changed it (help.openai.com/articles/20001745)."""

    SETTLE = 30  # seconds it gets to finish up after the result is right; it doesn't tell us when it's done

    def __init__(self) -> None:
        from squawl.backends import detect

        self.mac = detect()

    def send(self, text: str) -> None:
        subprocess.run(["pbcopy"], input=text.encode(), check=True)
        self.mac.key("ctrl+space")
        time.sleep(2)
        self.mac.key("cmd+v")
        time.sleep(0.5)
        self.mac.key("Return")

    def stop(self) -> None:
        """Esc twice ends its task and leaves it open for the next one."""
        self.mac.key("Escape")
        time.sleep(0.2)
        self.mac.key("Escape")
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
        if hands:
            hands.send(task.say)
        else:
            if MAC:
                subprocess.run(["pbcopy"], input=task.say.encode())
                print("  It's on your clipboard.")
            input("  Press Enter here at the moment you send it. ")
        print("  h = I had to help or allow something   d = it says it's done   x = it gave up")
        started, over, keys = time.monotonic(), lambda pressed: pressed in ("d", "x"), single_keys()
    with keys:
        while (now := time.monotonic() - started) < limit:
            pressed = key() if who != "squawl" else ""
            result["helped"] += pressed == "h"
            if result["seconds"] is None and right():
                result["seconds"] = round(now, 1)
                limit = min(limit, now + (hands.SETTLE if hands else 90))  # it may still be checking its work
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
    p.add_argument("--tries", type=int, default=3)
    p.add_argument("--limit", type=float, default=600, help="seconds per try")
    p.add_argument("--note", default="", help="plan, speed setting and version, for the results file")
    p.add_argument("--fastest", action="store_true", help="the second run, see the rules. Squawl's settings are set for you, Skydive's aren't")
    p.add_argument("--hand-over", action="store_true", help="give Skydive its tasks by itself, with Control+Space")
    p.add_argument("--yes", action="store_true", help="don't ask before closing windows")
    args = p.parse_args()
    who = args.who.lower()
    squawl = [str(Path(sys.executable).with_name("squawl"))]
    if args.fastest and who == "squawl":
        squawl += ["--fast", "--pace", "fast"]
        args.note = args.note or "fastest settings: --fast --pace fast"
    tasks = [t for t in TASKS if args.only in t.name and (MAC or not t.mac_only)]
    if not tasks:
        return p.error("no such task")
    print(f"{len(tasks)} tasks, {args.tries} tries each, at most {args.limit / 60:g} minutes per try.")
    print("Close your own windows first. TextEdit, Preview and Finder windows are closed without saving between tries.")
    if who == "skydive":
        print(f"In ChatGPT's settings, Skydive's Action speed must be on {'Fast' if args.fastest else 'Balanced'}, and its microphone muted.")
        args.note = " | ".join(filter(None, [args.note, f"Action speed {'Fast' if args.fastest else 'Balanced'}"]))
    if not args.yes and input("Ready? [y/N] ").strip().lower() != "y":
        return 1
    hands = HandOver() if args.hand_over else None
    folder = Path.home() / "Desktop" / "Race"
    server = ThreadingHTTPServer(("127.0.0.1", 8123), partial(Pages, directory=str(HERE / "site")))
    threading.Thread(target=server.serve_forever, daemon=True).start()
    was_dark, now = dark(), datetime.now(timezone.utc)
    version = subprocess.run([squawl[0], "--version"], capture_output=True, text=True).stdout.strip() if who == "squawl" else ""
    label = who + ("-fastest" if args.fastest else "")
    out = HERE / "results" / f"{label}-{now:%Y%m%d-%H%M%S}.json"
    logs = HERE / "logs"
    out.parent.mkdir(exist_ok=True)
    logs.mkdir(exist_ok=True)
    chip = subprocess.run(["sysctl", "-n", "machdep.cpu.brand_string"], capture_output=True, text=True).stdout.strip() if MAC else platform.processor()
    record = {"who": label, "version": version, "note": args.note, "date": f"{now:%Y-%m-%d}", "system": f"macOS {platform.mac_ver()[0]}" if MAC else platform.platform(),
              "chip": chip, "limit": args.limit, "tries": []}
    try:
        for n in range(1, args.tries + 1):  # a full round at a time, so a slow hour hits every task alike
            for task in tasks:
                tidy_windows()
                print(f"\n{task.name}, try {n}...", flush=True)
                r = attempt(task, who, folder, args.limit, squawl, logs / f"{label}-{task.name}-{n}.txt", hands)
                if args.fastest and "dollars" in r:
                    r["dollars"] = round(r["dollars"] * 2, 4)  # fast mode's price
                record["tries"].append({"try": n, **r})
                out.write_text(json.dumps(record, indent=1) + "\n")
                print(f"  {'solved in ' + str(r['seconds']) + ' s' if r['solved'] else 'missed'}"
                      + (f", helped {r['helped']} times" if r["helped"] else "") + (f", ${r['dollars']:.2f}" if "dollars" in r else ""))
    except KeyboardInterrupt:
        print("\nStopped early. What's done is saved.")
    finally:
        if MAC and dark() != was_dark:
            set_dark(was_dark)
        server.shutdown()
        if folder.exists() and (folder / MARK).exists():
            shutil.rmtree(folder)
    done = record["tries"]
    solved = sorted(r["seconds"] for r in done if r["solved"])
    print(f"\n{label}: solved {len(solved)} of {len(done)}" + (f", middle time {solved[len(solved) // 2]} s" if solved else "")
          + (f", about ${sum(r.get('dollars', 0) for r in done):.2f} in all" if who == "squawl" else ""))
    print(f"Saved {out}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
