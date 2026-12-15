"""A conversation with Squawl: typed or spoken requests in, actions and (spoken) replies out.

Who was that for? Cheapest check first:
  * Squawl's name anywhere, or the talk key: for Squawl.
  * The sentence after a bare "Hey Squawl": for Squawl.
  * Mid-task, a plain "stop", "keep going", "ask me" or "slow down": for Squawl.
  * Other speech in the few seconds after Squawl answers, or while it works: ask the
    model. If it can't tell, Squawl asks "Was that for me?" (not mid-task).
  * Anything else is ignored and never leaves your device.

If you stop or get cut off mid-sentence ("email the report to..."), Squawl waits for the
rest, then asks for it. It never acts on half a request.
"""

from __future__ import annotations

import queue
import re
import threading
import time
from collections import deque
from typing import Callable

from . import pace
from .computer import Computer
from .presence import Presence
from . import name as my_name
from .voice.addressed import STOP, STOP_NOW, check, strip_name

FOLLOWUP_SECONDS = 8.0
# After half a sentence, wait this long for the rest before asking for it.
REST_SECONDS = 2.5
YES = re.compile(r"^\W*(y|yes|yeah|yep|yup|sure|ok|okay|go ahead|go for it|do it|allow|please do|go|fine|confirm)\b", re.I)
NO = re.compile(r"^\W*(n|no|nope|nah|don'?t do|do not|stop|cancel)\b", re.I)
# Yes, and don't ask again until this task is done.
KEEP_GOING = re.compile(r"\b(all|everything|keep going|carry on|finish it|until (it'?s|you'?re) done|don'?t ask|"
                        r"stop asking|no more questions|for the rest|just do it)\b", re.I)
# Said with a request: do the whole task without asking.
NO_ASKING = re.compile(r"\b(don'?t ask|without asking|no need to ask|don'?t check with me|without checking|"
                       r"no questions|just do it|on your own)\b", re.I)
# The same, said mid-task. Stricter, since "make all the roofs red" is a request.
CARRY_ON = re.compile(r"\b(keep going|carry on|finish it|don'?t ask|stop asking|no more questions|just do it)\b", re.I)
# Said mid-task: go back to asking before each step.
ASK_AGAIN = re.compile(r"\b(ask me|ask first|ask before|check with me)\b", re.I)

# Short enough to obey mid-task without the name.
NAMELESS = re.compile(r"^\W*(?:(?:just )?keep going|carry on|finish it|ask me(?: first)?)\W*$", re.I)

# Words a finished request doesn't end on ("open the", "email it to").
_DANGLING = re.compile(r"\b(a|an|the|and|or|but|because|to|of|for|with|from|into|my|your|his|her|their|our|if|when|um|uh)"
                       r"\W*$|(\.\.\.|\u2026|[,\-\u2013\u2014])\s*$", re.I)
# Said when there's nothing to add to half a sentence.
THATS_ALL = re.compile(r"^\W*(?:no|nope|nothing|that'?s (?:it|all)|go ahead|just that|just do (?:it|that))\b", re.I)


def unfinished(text: str) -> bool:
    """Does this sound like someone stopped, or was cut off, mid-sentence?"""
    return not text.rstrip().endswith("?") and bool(_DANGLING.search(text))


def _trim(half: str) -> str:
    return half.rstrip(" .\u2026,-")


def parse_answer(text: str) -> tuple[bool, bool]:
    """A reply to "Okay to ...?" as (allowed, keep going without asking)."""
    t = strip_name(text).strip()
    if t.lower() == "a":
        return True, True
    if NO.match(t):
        return False, False
    if KEEP_GOING.search(t):
        return True, True
    return bool(YES.match(t)), False
ANSWER_SECONDS = 30.0


def describe(name: str, args: dict) -> str:
    """An action in plain words, for asking permission out loud."""
    text = str(args.get("text") or "")
    short = text if len(text) <= 40 else text[:37] + "\u2026"
    return {
        "left_click": "click there", "double_click": "double-click there", "triple_click": "triple-click there",
        "right_click": "right-click there", "middle_click": "middle-click there",
        "left_click_drag": "drag that", "left_mouse_down": "press the mouse button", "left_mouse_up": "release the mouse button",
        "click_points": f"click {len(args.get('points') or [])} spots",
        "paste_text": f"paste {text.count(chr(10)) + 1} lines" if "\n" in text else f"paste \u201c{short}\u201d",
        "scroll": f"scroll {args.get('scroll_direction', '')}".strip(),
        "type": f"type \u201c{short}\u201d", "key": f"press {short}", "hold_key": f"hold {short}",
    }.get(name, name.replace("_", " "))


# "what's this?", "fix that", "click here": the user is probably pointing with the mouse.
_POINTING = re.compile(r"\b(this|that|these|those|here|there|it)\b", re.I)


class Session:
    def __init__(self, agent, computer: Computer, presence: Presence | None = None, speaker=None,
                 listener=None, judge: Callable[[str, str], bool | None] | None = None,
                 log: Callable[[str], None] = print) -> None:
        self.agent, self.computer = agent, computer
        self.presence = presence or Presence()
        self.speaker, self.listener, self.judge, self.log = speaker, listener, judge, log
        self.busy = threading.Event()
        self.awaiting = threading.Event()  # Squawl asked "okay to ...?" and waits for yes/no
        self._answers: queue.Queue[str] = queue.Queue()
        self.trust_task = False  # "keep going": don't ask again until this request is done
        self.queued: list[str] = []  # requests made while busy, run in order
        self.followup_until = 0.0
        self.task = ""  # what Squawl is working on
        self.history: deque[tuple[str, str]] = deque(maxlen=3)  # (request, reply), for the judge
        self._called = False  # you said just "Hey Squawl": the next sentence is for it
        self._held = ""  # half a sentence, waiting for the rest
        self._cut = False  # the sentence being handled was interrupted
        self._unsure = ""  # what Squawl heard before asking "Was that for me?"

    # ---- doing things ------------------------------------------------------------------------
    def pointing_note(self, request: str) -> str:
        """If the request says "this"/"that"/"here", tell the model where the mouse pointer is,
        in the same coordinates as its screenshots. Sent only along with a request you made."""
        if not _POINTING.search(request):
            return ""
        try:
            x, y = self.computer._to_view(*self.computer.backend.cursor_position())
        except Exception:
            return ""
        return (f"\n\n(The user's mouse pointer is at x={x}, y={y} in screenshot coordinates; "
                f"\"this\", \"that\" or \"here\" may mean what's under it.)")

    def ask(self, request: str) -> str:
        """Handle one request to the end (blocking): think, act, answer."""
        self.task, self._unsure = request, ""
        self.trust_task = bool(NO_ASKING.search(request))
        if self.trust_task:
            self.log(f"{my_name()} won't ask until this is done. Say \u201c{my_name()}, ask me\u201d to change that.")
        request += self.pointing_note(request)
        self.busy.set()
        self.computer.last_done = time.monotonic()
        self.computer.stop_event.clear()
        self.presence.state("thinking")
        try:
            reply = self.agent.ask(request)
        except Exception as exc:  # network, credentials...: tell the user, don't crash
            self.presence.state("oops", "Something went wrong.")
            self.log(f"squawl: {type(exc).__name__}: {exc}")
            return ""
        finally:
            self.busy.clear()
        if self.computer.stop_event.is_set():
            self.presence.state("oops", reply)
            return reply
        self.history.append((self.task, reply))
        self.reply(reply)
        if self.queued:
            threading.Thread(target=self.ask, args=(self.queued.pop(0),), daemon=True).start()
        return reply

    def later(self, request: str) -> None:
        """Run a request after the current one."""
        self.queued.append(request)
        self.log(f"Next up: {request}")
        self.presence.progress(f"Next up: {request}")

    def reply(self, text: str) -> None:
        self.presence.state("speaking", text)
        if self.speaker:
            self._say_out_loud(text)
        else:
            time.sleep(min(6.0, 1.5 + len(text) / 40))
        self.followup_until = time.monotonic() + FOLLOWUP_SECONDS
        self.presence.state("done" if self.listener is None else "listening")

    # ---- permission -----------------------------------------------------------------------------
    def keep_going(self) -> None:
        """Stop asking until the current request is done."""
        self.trust_task = True
        self._note("Okay, I'll keep going until it's done.")

    def ask_again(self) -> None:
        """Go back to asking before each step."""
        self.trust_task = False
        self._note("Okay, I'll ask before each step.")

    def while_busy(self, text: str) -> bool:
        """Handle "keep going" or "ask me" said mid-task. Returns False for anything else."""
        if ASK_AGAIN.search(text):
            self.ask_again()
        elif CARRY_ON.search(text) and not STOP.match(text):
            self.keep_going()
        else:
            return False
        return True

    def take(self, request: str) -> None:
        """Act on something said or typed to Squawl."""
        busy = self.busy.is_set()
        new_pace = pace.change(self.computer.gap, request)
        if STOP_NOW.match(request) or (busy and STOP.match(request) and not CARRY_ON.search(request)):
            self.stop()
        elif new_pace:
            label, self.computer.gap = new_pace
            self._note(f"Okay, my pace is {label} now.")
        elif not busy:
            threading.Thread(target=self.ask, args=(request,), daemon=True).start()
        elif not self.while_busy(request):
            self.later(request)

    def _note(self, text: str) -> None:
        self.log(text)
        if self.speaker:
            self._say_out_loud(text)

    def confirm(self, name: str, args: dict) -> bool:
        """Ask before an action and wait for a spoken or typed yes/no (no means no;
        silence for 30 seconds means no). "Keep going" covers the rest of this request."""
        if self.trust_task:
            return True
        return self.ask_user(f"Okay to {describe(name, args)}?")

    def ask_user(self, question: str) -> bool:
        """Ask a yes/no question and wait for a spoken or typed answer."""
        self.log(f"{my_name()} asks: {question}  (yes / no / keep going)")
        while not self._answers.empty():
            self._answers.get_nowait()
        self.awaiting.set()
        self.presence.state("asking", question)
        try:
            if self.speaker:
                self._say_out_loud(question)
            try:
                answer = self._answers.get(timeout=ANSWER_SECONDS)
            except queue.Empty:
                self.log("No answer, so I won't.")
                return False
        finally:
            self.awaiting.clear()
        ok, trust = parse_answer(answer)
        if trust:
            self.keep_going()
        self.presence.state("working" if ok else "thinking")
        return ok

    def answer(self, text: str) -> bool:
        """Deliver a yes/no to a pending question. Returns False if nothing was asked."""
        if not self.awaiting.is_set():
            return False
        self._answers.put(text)
        return True

    def _say_out_loud(self, text: str) -> None:
        if self.listener:
            self.listener.paused.set()
        try:
            self.speaker.speak(text)
        finally:
            if self.listener:
                time.sleep(0.3)
                self.listener.paused.clear()

    def stop(self) -> None:
        self.queued.clear()
        self._held = ""
        self.computer.stop_event.set()
        if self.speaker:
            self.speaker.stop()
        self.presence.state("oops", "Stopped.")

    # ---- listening -------------------------------------------------------------------------------
    def hear(self, text: str, started: float | None = None, cut: bool = False) -> None:
        """Handle one thing the microphone heard. `started` is when they began to speak:
        by now they've finished, paused and been transcribed, which takes a while.
        `cut` means they were interrupted."""
        if self.awaiting.is_set():  # Squawl asked a yes/no question: this is the answer
            self.presence.heard(text, True)
            self.log(f"you> {text}")
            self.answer(text)
            return
        in_window = (time.monotonic() if started is None else started) < self.followup_until
        called, self._called = self._called and in_window, False
        unsure, self._unsure = self._unsure if in_window else "", ""
        forced = self.listener.take_forced() if self.listener else False
        named, request = check(text)
        held, self._held, self._cut = self._held, "", cut
        if held and in_window:
            self._rest(held, text, request)
        elif named or called or forced:
            self._for_me(text, request)
        elif unsure and (YES.match(text) or NO.match(text)):
            if YES.match(text):
                self._for_me(unsure, unsure)
            else:
                self._not_for_me(unsure)
        elif self.busy.is_set():
            if STOP_NOW.match(text) or NAMELESS.match(text) or pace.change(0, text):
                self._for_me(text, text)
            else:  # in the background, so "stop" is still heard while the model decides
                threading.Thread(target=self._judge, args=(text, True), daemon=True).start()
        elif in_window:
            self._judge(text, False)
        else:
            self._not_for_me(text)

    def _context(self) -> str:
        """What the judge needs to know: the last few exchanges and the current task."""
        lines = [f"User: {asked[:300]}\n{my_name()}: {reply[-300:]}" for asked, reply in self.history]
        if self.busy.is_set():
            lines.append(f"User: {self.task[:300]}\n({my_name()} is working on this now.)")
        return "\n".join(lines) or "(none yet)"

    def _judge(self, text: str, mid_task: bool) -> None:
        try:
            # Without a judge, assume a reply is a reply and mid-task talk isn't.
            meant = self.judge(text, self._context()) if self.judge else not mid_task
        except Exception as exc:
            self.log(f"squawl: couldn't check who that was for ({exc}); ignoring it")
            meant = False
        if meant:
            self._for_me(text, text)
        elif meant is None and not mid_task:
            self.presence.state("asking", "Was that for me?")
            self._note("Was that for me?")
            self._unsure = text
            self.followup_until = time.monotonic() + FOLLOWUP_SECONDS
        else:
            self._not_for_me(text)

    def _for_me(self, text: str, request: str) -> None:
        self.presence.heard(text, True)
        self.log(f"you> {text}")
        if request and (self._cut or unfinished(request)) and not STOP.match(request):
            self._hold(request)
            return
        if request:
            self.take(request)
            return
        self._called = True  # just "Hey Squawl"
        self.followup_until = time.monotonic() + FOLLOWUP_SECONDS
        self.presence.state("wake")

    # ---- half sentences ---------------------------------------------------------------------------
    def _hold(self, half: str) -> None:
        """Keep half a sentence until the rest arrives. Never act on it alone."""
        self._held = half
        self.followup_until = time.monotonic() + REST_SECONDS + FOLLOWUP_SECONDS
        if not self.busy.is_set() and not (self.listener and self.listener.paused.is_set()):
            self.presence.state("listening", f"\u201c{half} \u2026\u201d")
        threading.Thread(target=self._ask_for_the_rest, args=(half,), daemon=True).start()

    def _ask_for_the_rest(self, half: str) -> None:
        def settled(seconds: float) -> bool:
            """Wait in silence. False if the rest came in the meantime."""
            until = time.monotonic() + seconds
            while time.monotonic() < until:
                if self._held != half:
                    return False
                if self.listener and (self.listener.hearing or self.listener.paused.is_set()):
                    until = time.monotonic() + seconds  # someone is talking: start over
                time.sleep(0.05)
            return self._held == half

        if not settled(REST_SECONDS):
            return
        self.presence.state("asking", f"I heard \u201c{half}\u201d. What's the rest?")
        self._note("I think I missed the end. What's the rest?")
        self.followup_until = time.monotonic() + FOLLOWUP_SECONDS
        if settled(FOLLOWUP_SECONDS):
            self._held = ""
            self.log(f"Never heard the rest of \u201c{half}\u201d, so I didn't start.")
            if not self.busy.is_set():
                self.presence.state("idle")

    def _rest(self, half: str, text: str, request: str) -> None:
        """The next thing said after half a sentence."""
        if STOP_NOW.match(request):
            self._for_me(text, request)
        elif THATS_ALL.match(request):
            self._cut = False
            self.presence.heard(text, True)
            self.log(f"you> {text}")
            self.take(_trim(half))
        else:
            self._for_me(text, f"{_trim(half)} {request}".strip())

    def _not_for_me(self, text: str) -> None:
        self.presence.heard(text, False)
        self.log(f"(heard, not for {my_name()}) {text}")
        if not self.busy.is_set():
            self.presence.state("ignored")

    def listen_forever(self) -> None:
        self.presence.state("idle")
        for text in self.listener.utterances():
            self.hear(text, self.listener.started, self.listener.cut)
