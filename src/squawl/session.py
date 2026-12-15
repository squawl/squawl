"""A conversation with Squawl: typed or spoken requests in, actions and (spoken) replies out.

The voice rules:
  * "Hey Squawl, ..." (or Squawl's name anywhere) is for Squawl.
  * For a few seconds after Squawl answers, you can reply without its name; the model
    checks whether you were talking to Squawl or to someone else.
  * Anything else is ignored and never leaves your machine.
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
YES = re.compile(r"^\W*(yes|yeah|yep|yup|sure|ok|okay|go ahead|go for it|do it|allow|please do|go|fine|confirm)\b", re.I)
ALL = re.compile(r"\b(all|everything|keep going|don'?t ask|stop asking|for the rest)\b", re.I)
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
        self.trust_task = False  # "yes to all": don't ask again until this request is done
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
        request += self.pointing_note(request)
        self.trust_task = False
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
        return reply

    def reply(self, text: str) -> None:
        self.presence.state("speaking", text)
        if self.speaker:
            self._say_out_loud(text)
        else:
            time.sleep(min(6.0, 1.5 + len(text) / 40))
        self.followup_until = time.monotonic() + FOLLOWUP_SECONDS
        self.presence.state("done" if self.listener is None else "listening")

    # ---- permission -----------------------------------------------------------------------------
    def confirm(self, name: str, args: dict) -> bool:
        """Ask before an action and wait for a spoken or typed yes/no (no means no;
        silence for 30 seconds means no). "Yes to all" covers the rest of this request."""
        if self.trust_task:
            return True
        question = f"Okay to {describe(name, args)}?"
        self.log(f"{my_name()} asks: {question}  (say or type yes / no / yes to all)")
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
        answer = strip_name(answer)  # "Squawl, yes" -> "yes"
        ok = bool(YES.match(answer))
        if ok and ALL.search(answer):
            self.trust_task = True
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
            self.presence.state("asking", f"Still on the last thing. Say “{my_name()}, stop” to cancel.")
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
