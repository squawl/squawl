"""How fast Squawl's own part is: clicking, typing, pasting and taking screenshots.

Runs on a private, invisible screen, without a model or a key. The model's thinking time isn't
included, and in real tasks it's usually most of the wait.

    sudo apt install xvfb xdotool xclip
    .venv/bin/python tests/bench.py

Results go to tests/results/, one file per run.
"""

from __future__ import annotations

import io
import json
import os
import platform
import statistics
import subprocess
import sys
import tempfile
import time
from datetime import datetime, timezone
from pathlib import Path

from PIL import Image
from test_x11 import APP, private_screen

from squawl import __version__, pace
from squawl.computer import Computer, fit_size

TEXT = "for number in range(10):\n    print(number)\n" * 48


def main() -> int:
    with private_screen() as number, tempfile.TemporaryDirectory() as tmp:
        os.environ["DISPLAY"] = number
        from squawl.backends.x11 import X11Backend

        out = Path(tmp) / "seen.json"
        app = subprocess.Popen([sys.executable, "-c", APP, str(out)])
        time.sleep(1.5)
        computer = Computer(X11Backend())
        seen = lambda: json.loads(out.read_text())  # noqa: E731
        results: dict[str, dict] = {}

        def timed(action, args):
            t = time.perf_counter()
            assert not computer.run(action, args).is_error
            return time.perf_counter() - t

        for name in ("calm", "normal", "fast"):
            computer.gap = pace.parse(name)
            count = {"calm": 5, "normal": 60, "fast": 500}[name]
            points = [[50 + (i * 37) % 600, 50 + (i * 53) % 400] for i in range(count)]
            rates, arrived = [], 0
            for _ in range(3):
                before = len(seen()["clicks"])
                rates.append(count / timed("click_points", {"points": points}))
                for _ in range(100):
                    if len(seen()["clicks"]) >= before + count:
                        break
                    time.sleep(0.05)
                arrived += [c[1:] for c in seen()["clicks"][before:]] == points
            results[f"clicks per second, {name}"] = {"median": round(statistics.median(rates), 1), "exact": f"{arrived} of 3 runs"}
        computer.gap = 0
        for action in ("type", "paste_text"):
            seconds, exact = [], 0
            for _ in range(3):
                computer.run("key", {"text": "ctrl+slash"})  # select all, and start from nothing
                computer.run("key", {"text": "Delete"})
                time.sleep(0.2)
                seconds.append(timed(action, {"text": TEXT}))
                time.sleep(0.5)
                exact += seen()["text"] == TEXT
            results[f"{action}, {len(TEXT)} characters, seconds"] = {"median": round(statistics.median(seconds), 2), "exact": f"{exact} of 3 runs"}
        results["screenshot, seconds"] = {"median": round(statistics.median(timed("screenshot", {}) for _ in range(10)), 3)}
        app.terminate()
    # A real desktop, from the demo video: the blank test screen would compress far too easily.
    shot = Image.open(Path(__file__).parents[1] / "web/media/demo-poster.jpg").convert("RGB")
    shot = shot.resize(fit_size(*shot.size), Image.LANCZOS)
    for label, options in (("0.1.0", {"optimize": True}), ("now", {"compress_level": 1})):
        seconds = []
        for _ in range(5):
            buf, t = io.BytesIO(), time.perf_counter()
            shot.save(buf, "PNG", **options)
            seconds.append(time.perf_counter() - t)
        results[f"compress a screenshot, {label}, seconds"] = {"median": round(statistics.median(seconds), 3), "bytes": buf.tell()}
    for name, r in results.items():
        print(f"{name:40} {r['median']:>10}   {r.get('exact', '')}")
    cpu = next((line.split(":")[1].strip() for line in open("/proc/cpuinfo") if line.startswith("model name")), platform.machine())
    now = datetime.now(timezone.utc)
    file = Path(__file__).parent / "results" / f"bench-{now:%Y%m%d-%H%M%S}.json"
    file.parent.mkdir(exist_ok=True)
    file.write_text(json.dumps({"squawl": __version__, "date": f"{now:%Y-%m-%d}", "cpu": cpu, "python": platform.python_version(),
                                "screen": "1280x800, Xvfb", "results": results}, indent=1) + "\n")
    print(f"Saved {file}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
