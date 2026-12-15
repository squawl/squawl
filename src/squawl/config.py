"""Squawl's settings file: ~/.config/squawl/env (or $XDG_CONFIG_HOME/squawl/env).

One VAR=value per line, e.g.

    SQUAWL_ANTHROPIC_API_KEY=sk-ant-...
    SQUAWL_COLOR=#FF7EB6

Lines starting with # are comments. Variables already set in the environment win,
so you can still override anything for one run. Keep the file private:
    chmod 600 ~/.config/squawl/env
"""

from __future__ import annotations

import os
import stat
import sys
from pathlib import Path


def path() -> Path:
    base = Path(os.environ.get("XDG_CONFIG_HOME") or Path.home() / ".config")
    new, old = base / "squawl" / "env", base / "sal" / "env"
    return old if not new.exists() and old.exists() else new


def legacy() -> list[str]:
    """Squawl was called Sal: honor SAL_ variables that have no SQUAWL_ one."""
    moved = []
    for name, value in list(os.environ.items()):
        if name.startswith("SAL_") and ("SQUAWL_" + name[4:]) not in os.environ:
            os.environ["SQUAWL_" + name[4:]] = value
            moved.append(name)
    return moved


def load(file: Path | None = None) -> list[str]:
    """Read the settings file into os.environ (without overriding). Returns the names loaded."""
    file = file or path()
    if not file.is_file():
        return []
    if file.stat().st_mode & (stat.S_IRGRP | stat.S_IROTH):
        print(f"squawl: {file} can be read by other users; run  chmod 600 {file}", file=sys.stderr)
    loaded = []
    for line in file.read_text().splitlines():
        line = line.strip()
        if not line or line.startswith("#") or "=" not in line:
            continue
        name, value = line.removeprefix("export ").split("=", 1)
        name, value = name.strip(), value.strip().strip("'\"")
        if name and name not in os.environ:
            os.environ[name] = value
            loaded.append(name)
    legacy()
    return loaded
