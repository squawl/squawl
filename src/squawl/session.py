"""A conversation with Squawl: typed or spoken requests in, actions and (spoken) replies out.

The voice rules:
  * "Hey Squawl, ..." (or Squawl's name anywhere) is for Squawl.
  * For a few seconds after Squawl answers, you can reply without its name; the model
    checks whether you were talking to Squawl or to someone else.
  * Anything else is ignored and never leaves your device.
  * "Squawl, stop" (or the stop hotkey) stops Squawl mid-task.
"""

from __future__ import annotations

import queue
import re
import threading
import time
from typing import Callable

from .computer import Computer
from .presence import Presence
from . import name as my_name
from .voice.addressed import STOP, check, strip_name

FOLLOWUP_SECONDS = 8.0
# "what's this?", "fix that", "click here": the user is probably pointing with the mouse.
YES = re.compile(r"^\W*(y|yes|yeah|yep|yup|sure|ok|okay|go ahead|go for it|do it|allow|please do|go|fine|confirm)\b", re.I)
NO = re.compile(r"^\W*(n|no|nope|nah|don'?t do|do not|stop|cancel)\b", re.I)
# Yes, and don't ask again until this task is done.
KEEP_GOING = re.compile(r"\b(all|everything|keep going|carry on|finish it|until (it'?s|you'?re) done|don'?t ask|"
                        r"stop asking|no more questions|for the rest|just do it)\b", re.I)
# Said with a request: do the whole task without asking.
NO_ASKING = re.compile(r"\b(don'?t ask|without asking|no need to ask|don'?t check with me|without checking|"
                       r"no questions|just do it|on your own)\b", re.I)
# Said mid-task: go back to asking before each step.
ASK_AGAIN = re.compile(r"\b(ask me|ask first|ask before|check with me|slow down)\b", re.I)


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
        "scroll": f"scroll {args.get('scroll_direction', '')}".strip(),
        "type": f"type \u201c{short}\u201d", "key": f"press {short}", "hold_key": f"hold {short}",
    }.get(name, name.replace("_", " "))


_POINTING = re.compile(r"\b(this|that|these|those|here|there|it)\b", re.I)


class Session:
    def __init__(self, agent, computer: Computer, presence: Presence | None = None, speaker=None,
                 listener=None, judge: Callable[[str, str], bool] | None = None,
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
        self.last_reply = ""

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
        self.trust_task = bool(NO_ASKING.search(request))
        if self.trust_task:
            self.log(f"{my_name()} won't ask until this is done. Say \u201c{my_name()}, ask me\u201d to change that.")
        request += self.pointing_note(request)
        self.busy.set()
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
        self.last_reply = reply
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
        elif KEEP_GOING.search(text) and not NO.match(text):
            self.keep_going()
        else:
            return False
        return True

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
        self.computer.stop_event.set()
        if self.speaker:
            self.speaker.stop()
        self.presence.state("oops", "Stopped.")

    # ---- listening -------------------------------------------------------------------------------
    def hear(self, text: str) -> None:
        """Handle one thing the microphone heard."""
        if self.awaiting.is_set():  # Squawl asked a yes/no question: this is the answer
            self.presence.heard(text, True)
            self.log(f"you> {text}")
            self.answer(text)
            return
        forced = self.listener.take_forced() if self.listener else False
        followup = forced or time.monotonic() < self.followup_until
        judge = (lambda heard: self.judge(heard, self.last_reply)) if self.judge else None
        try:
            addressed, request = check(text, followup=followup and not forced, judge=judge)
        except Exception as exc:
            self.log(f"squawl: couldn't check who that was for ({exc}); ignoring it")
            addressed, request = False, text
        addressed = addressed or forced
        self.presence.heard(text, addressed)
        if not addressed:
            self.log(f"(heard, not for {my_name()}) {text}")
            if not self.busy.is_set():
                self.presence.state("ignored")
            return
        self.log(f"you> {text}")
        if STOP.match(request) or (self.busy.is_set() and STOP.search(request)):
            self.stop()
            return
        if self.busy.is_set():
            if not self.while_busy(request):
                self.later(request)
            return
        if not request:  # just "Hey Squawl"
            self.presence.state("wake")
            self.followup_until = time.monotonic() + FOLLOWUP_SECONDS
            return
        threading.Thread(target=self.ask, args=(request,), daemon=True).start()

    def listen_forever(self) -> None:
        self.presence.state("idle")
        for text in self.listener.utterances():
            self.hear(text)
