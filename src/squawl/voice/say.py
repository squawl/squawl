"""What Squawl says out loud, as opposed to what it shows.

The model writes both (see SPOKEN in squawl.providers.common): what to say goes between
<say> and </say>, already worded the way people talk, in whatever language they're using.
This file only separates the two and tidies up what can't be spoken.

The model can't hear the voice. If it gets a name wrong, put the sound you want in
~/.config/squawl/say.txt, one per line:
    Nguyen = win
"""

from __future__ import annotations

import re
import unicodedata

from .. import config

# Without a <say> part, read this much of the reply (about 25 seconds).
LIMIT = 350
_SAY = re.compile(r"\s*<say>(.*?)(?:</say>|\Z)\s*", re.S | re.I)


def split(reply: str) -> tuple[str, str]:
    """A reply as (what to say, what to show)."""
    spoken = "\n".join(part.strip() for part in _SAY.findall(reply) if part.strip())
    shown = _SAY.sub("\n\n", reply).strip()
    return spoken or _opening(shown), shown or spoken


def _opening(text: str) -> str:
    text = speakable(text)
    if len(text) <= LIMIT:
        return text
    stops = [m.end() for m in re.finditer(r"[.!?](?=\s)", text[:LIMIT])]
    return text[:stops[-1]] if stops else text[:LIMIT].rsplit(" ", 1)[0]


def speakable(text: str) -> str:
    """Drop Markdown, code blocks and emoji, then apply your pronunciations."""
    text = re.sub(r"```.*?(?:```|\Z)", "\n", text, flags=re.S)
    text = re.sub(r"\[([^\]]+)\]\([^)]+\)", r"\1", text)  # links: keep the words
    text = re.sub(r"https?://\S+", "a link", text)
    text = re.sub(r"^\s*(?:[-*•>]|#{1,6})\s+", "", text, flags=re.M)
    text = re.sub(r"[*`|]+", " ", text)
    text = "".join(c for c in text if unicodedata.category(c) not in ("So", "Sk") and c not in "️‍")
    for word, sound in _your_words().items():
        text = re.sub(rf"(?<!\w){re.escape(word)}(?!\w)", lambda _, s=sound: s, text)
    return "\n".join(line for line in (" ".join(line.split()) for line in text.splitlines()) if line)


def _your_words() -> dict[str, str]:
    """Read every time, so an edit is heard in the next reply."""
    file = config.path().with_name("say.txt")
    if not file.is_file():
        return {}
    pairs = (line.partition("=") for line in file.read_text(encoding="utf-8").splitlines() if not line.startswith("#"))
    return {word.strip(): sound.strip() for word, eq, sound in pairs if eq and word.strip()}
