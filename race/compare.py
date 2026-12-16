"""Put race results side by side: every try, and the middle time of the solved ones.

    python race/compare.py race/results/squawl-fastest-20261216-*.json race/results/skydive-fastest-*.json

Files from the same agent are added together, so leave out the runs you don't want counted.
"""

from __future__ import annotations

import json
import statistics
import sys
from pathlib import Path


def tries(files: list[Path]) -> dict[str, dict[str, list[float | None]]]:
    """{agent: {task: [seconds, seconds, None for a miss]}}"""
    found: dict = {}
    for file in files:
        run = json.loads(Path(file).read_text())
        for t in run["tries"]:
            found.setdefault(run["who"], {}).setdefault(t["task"], []).append(t["seconds"] if t["solved"] else None)
    return found


def middle(times: list[float | None]) -> float | None:
    solved = [t for t in times if t is not None]
    return round(statistics.median(solved), 1) if solved else None


def show(times: list[float | None]) -> str:
    return ", ".join("miss" if t is None else f"{t:.1f}" for t in times)


def main(files: list[Path]) -> None:
    agents = tries(files)
    tasks = [t for t in dict.fromkeys(t for a in agents.values() for t in a) if all(middle(a.get(t, [])) for a in agents.values())]
    for who, done in agents.items():
        every = [t for times in done.values() for t in times]
        print(f"{who}: solved {len(every) - every.count(None)} of {len(every)}, middle times add up to {sum(middle(done[t]) for t in tasks):.1f} s")
    print("\n" + f"{'':10}" + "".join(f"{who:>30}" for who in agents))
    for t in tasks:
        print(f"{t:10}" + "".join(f"{middle(a[t]):>7.1f} s {'(' + show(a[t]) + ')':>21}" for a in agents.values()))


if __name__ == "__main__":
    if len(sys.argv) < 2:
        sys.exit(__doc__)
    main([Path(f) for f in sys.argv[1:]])
