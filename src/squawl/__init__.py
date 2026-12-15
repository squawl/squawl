"""Squawl: an open-source AI agent that operates your devices."""

import os

__version__ = "0.2.0"
DEFAULT_NAME = "Squawl"


def name() -> str:
    """What you call your Squawl: SQUAWL_NAME (or --name), else "Squawl"."""
    return " ".join(os.environ.get("SQUAWL_NAME", "").split()) or DEFAULT_NAME
