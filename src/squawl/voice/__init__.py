"""Voice for Squawl: it listens (speech-to-text), talks back (text-to-speech), and
works out whether you're talking to it. Everything runs locally; only what's
meant for Squawl is sent to the AI.

Optional install: pip install -e ".[voice]"
"""

import os
from pathlib import Path


def data_dir(*parts: str) -> Path:
    """Where Squawl keeps downloaded models (voices, Whisper)."""
    base = Path(os.environ.get("XDG_DATA_HOME") or Path.home() / ".local" / "share")
    path = base.joinpath("squawl", *parts)
    old = base.joinpath("sal", *parts)  # downloaded before the rename
    if not path.exists() and old.is_dir() and any(old.iterdir()):
        return old
    path.mkdir(parents=True, exist_ok=True)
    return path
