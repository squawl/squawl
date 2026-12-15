"""Is this sentence for Squawl?

1. It starts with or contains its name ("Hey Squawl, ...", "..., Squawl?"): yes.
   If you've named yours (SQUAWL_NAME, e.g. "Pixel"), that name works, and "Squawl"
   always works too. Near-misses right after "hey" count ("hey pixle"), because
   speech recognition spells unusual names in creative ways.
2. It just answered and is in its short follow-up window: ask the model, because
   people reply without the name ("yes, do it") but also talk to someone else
   ("want dinner at 7?").
3. Otherwise: no, and it's never sent anywhere.
"""

from __future__ import annotations

import difflib
import functools
import re
from typing import Callable

from .. import name

# Speech recognition usually writes "Squawl" as "Squall", sometimes "Squawk" or "Quall".
SQUAWL = ["squawl", "squall", "squawk", "squal", "skwal", "quall"]
# Real words it also hears for "Squawl": they only count right after "hey".
SQUAWL_HEY_ONLY = ["school"]
_GREETING = r"(?:hey|hi|hello|ok|okay|yo)"
STOP = re.compile(r"^\W*(?:stop|cancel|halt|never ?mind|abort)\b", re.I)


@functools.lru_cache(maxsize=8)
def _patterns(custom: str):
    names = [re.escape(custom.lower())] if custom.lower() != "squawl" else []
    names += SQUAWL
    any_name = "(?:" + "|".join(names) + ")"
    leading = re.compile(rf"^\W*(?:(?:{_GREETING}\W+)?{any_name}|{_GREETING}\W+(?:{'|'.join(SQUAWL_HEY_ONLY)}))\b\W*", re.I)
    anywhere = re.compile(rf"\b{any_name}\b", re.I)
    greeting_word = re.compile(rf"^\W*{_GREETING}\W+([\w'-]+(?:\s[\w'-]+)?)\b\W*", re.I)
    return leading, anywhere, greeting_word


def _close(heard: str, target: str) -> bool:
    return difflib.SequenceMatcher(None, heard.lower(), target.lower()).ratio() >= 0.75


def _near_miss(text: str) -> int | None:
    """If text starts with a greeting and then something close to the name ("hey pixle"
    for "Pixel", or "hey pick cell" for two words), return where the request starts."""
    _, _, greeting_word = _patterns(name())
    m = greeting_word.match(text)
    if not m:
        return None
    words = m.group(1)
    if _close(words, name()):
        return m.end()
    first = words.split()[0]
    if _close(first, name()):
        return m.start(1) + len(first)
    return None


def strip_name(text: str) -> str:
    """Remove a leading "Hey <name>," from what was said."""
    text = text.strip()
    m = _patterns(name())[0].match(text)
    end = m.end() if m else _near_miss(text)
    return text[end:].lstrip(" ,.!?").strip() if end is not None else text


def check(text: str, followup: bool = False, judge: Callable[[str], bool] | None = None) -> tuple[bool, str]:
    """Return (meant_for_squawl, request). The request has a leading "Hey <name>" removed;
    it's empty if you only said the name."""
    text = text.strip()
    leading, anywhere, _ = _patterns(name())
    m = leading.match(text)
    end = m.end() if m else _near_miss(text)
    if end is not None:
        return True, text[end:].lstrip(" ,.!?").strip()
    if anywhere.search(text):
        return True, text
    if followup:
        return (judge(text) if judge else True), text
    return False, text
