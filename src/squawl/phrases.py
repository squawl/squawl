"""The few things Squawl understands by itself, without asking the model.

They're here because they must be instant, or because permission shouldn't rest on a guess.
Only a whole sentence counts: "keep going" does, "ask Ann to keep going" doesn't. So a
longer sentence is always a request, and never a yes.
"""

from __future__ import annotations

import re

_FILLER = re.compile(r"\b(?:please|just|now|okay|ok|and|then|so|thanks|thank you|a bit|a little)\b", re.I)


class Only:
    """Matches text made of nothing but these phrases and filler. Longer phrases go first."""

    def __init__(self, phrases: str) -> None:
        self.phrases = phrases
        self._find = re.compile(rf"\b(?:{phrases})(?![\w'])", re.I)

    def inside(self, text: str) -> bool:
        return bool(self._find.search(_straight(text)))

    def match(self, text: str) -> bool:
        rest, found = self._find.subn(" ", _straight(text))
        return found > 0 and not re.search(r"\w", _FILLER.sub(" ", rest))


def _straight(text: str) -> str:
    """Curly and missing apostrophes read the same as straight ones."""
    return re.sub(r"\b(don|it|that|wasn|you)(t|s|re)\b", r"\1'\2", text.replace("\u2019", "'"), flags=re.I)


YES = Only(r"yes|yeah|yep|yup|sure|okay|ok|go ahead|go for it|do it|do that|allow(?: it| that)?|go|that's fine|fine|confirm|"
           r"of course|sounds good|that's right|correct|right")
NO = Only(r"nope|no|nah|not for you|it wasn't|not you|never ?mind")
KEEP_GOING = Only(r"to (?:all|everything)|keep going|carry on|finish it|just do it|(?:until|till) (?:it's|you're) done|"
                  r"don't ask(?: me)?(?: again| anymore)?|stop asking(?: me)?|no more questions|for the rest")
_YES_TO_ALL = Only(f"{KEEP_GOING.phrases}|{YES.phrases}")
ASK_ME = Only(r"ask me(?: first| before| again| each time| every time)?|ask first|check with me(?: first)?")
STOP = Only(r"stop(?: it| that)?|cancel(?: it| that)?|halt|never ?mind|abort")
AGAIN = Only(r"say (?:that|it) again|repeat that|what did you say")
THATS_ALL = Only(r"nothing(?: else)?|nope|no|that's (?:it|all)|go ahead|just (?:that|do it|do that)")

# At the end of a request, or up front before a comma: do the whole task without asking.
_HANDS_OFF = (r"(?:don't ask(?: me)?(?: again| anything| first)?|without (?:asking|checking with)(?: me)?|no questions(?: asked)?|"
              r"no need to ask(?: me)?|don't check with me|just do it)")
_NO_ASKING = re.compile(rf"\b{_HANDS_OFF}(?:\s+please)?\W*$|^\W*{_HANDS_OFF}\s*[,.;:]", re.I)

# Words a finished request doesn't end on ("open the", "email it to").
_DANGLING = re.compile(r"\b(a|an|the|and|or|but|because|to|of|for|with|from|into|my|your|his|her|their|our|if|when|um|uh)"
                       r"\W*$|(\.\.\.|…|[,\-–—])\s*$", re.I)


def no_asking(request: str) -> bool:
    """Was this request made with "don't ask" or similar?"""
    return bool(_NO_ASKING.search(_straight(request)))


def parse_answer(text: str) -> tuple[bool, bool]:
    """A reply to "Okay to ...?" as (allowed, keep going without asking)."""
    ok = _YES_TO_ALL.match(text)
    return ok, ok and KEEP_GOING.inside(text)


def unfinished(text: str) -> bool:
    """Does this sound like someone stopped, or was cut off, mid-sentence?"""
    return not text.rstrip().endswith("?") and bool(_DANGLING.search(text))
