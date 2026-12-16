"""OpenAI agent (Responses API with the `computer` tool).

OpenAI describes actions differently from Claude (`click` with a button,
`keypress` with a list of keys, scroll in pixels...). `translate()` turns each
one into the same calls the Claude agent uses, so both providers share
squawl.computer and the platform backends.
"""

from __future__ import annotations

import json
from collections import Counter
from dataclasses import dataclass, field
from typing import Any, Callable

import openai

from ..computer import Computer, Stopped
from ..voice.say import split
from .common import DEFAULT_EFFORT, DEFAULT_MODELS, TOOL_NAMES, TOOLS, count, system_prompt

DEFAULT_MODEL = DEFAULT_MODELS["openai"]

# OpenAI key names -> X keysym names used by the backends.
_KEYS = {
    "ENTER": "Return", "RETURN": "Return", "ESC": "Escape", "ESCAPE": "Escape", "TAB": "Tab",
    "BACKSPACE": "BackSpace", "DELETE": "Delete", "DEL": "Delete", "INSERT": "Insert",
    "SPACE": "space", "HOME": "Home", "END": "End", "PAGEUP": "Page_Up", "PAGEDOWN": "Page_Down",
    "UP": "Up", "DOWN": "Down", "LEFT": "Left", "RIGHT": "Right",
    "ARROWUP": "Up", "ARROWDOWN": "Down", "ARROWLEFT": "Left", "ARROWRIGHT": "Right",
    "CTRL": "ctrl", "CONTROL": "ctrl", "ALT": "alt", "OPTION": "alt", "SHIFT": "shift",
    "CMD": "super", "META": "super", "SUPER": "super", "WIN": "super", "COMMAND": "super",
    "CAPSLOCK": "Caps_Lock",
}
_MODIFIERS = {"ctrl", "alt", "shift", "super"}
PIXELS_PER_WHEEL_CLICK = 100
_FUNCTIONS = [{"type": "function", "name": t["name"], "description": t["description"],
               "parameters": t["input_schema"], "strict": False} for t in TOOLS]
# Squawl's effort levels -> OpenAI reasoning effort.
_EFFORT = {"low": "low", "medium": "medium", "high": "high", "xhigh": "high", "max": "high"}


def _key(name: str) -> str:
    upper = name.upper()
    if upper in _KEYS:
        return _KEYS[upper]
    if len(upper) > 1 and upper[0] == "F" and upper[1:].isdigit():
        return upper  # F1..F24
    return name.lower() if len(name) == 1 else name


def _mods(keys: list[str] | None) -> str | None:
    mods = [_key(k) for k in (keys or [])]
    return "+".join(m for m in mods if m in _MODIFIERS) or None


def translate(action: dict[str, Any]) -> list[tuple[str, dict[str, Any]]]:
    """Map one OpenAI computer action to Computer.run(name, args) calls."""
    kind = action["type"]
    mods = _mods(action.get("keys")) if kind != "keypress" else None

    def with_mods(args: dict[str, Any]) -> dict[str, Any]:
        return {**args, "text": mods} if mods else args

    if kind == "click":
        button = action.get("button", "left")
        name = {"left": "left_click", "right": "right_click", "wheel": "middle_click"}.get(button)
        if name is None:
            # back/forward mouse buttons: use the browser shortcuts instead.
            return [("key", {"text": "alt+Left" if button == "back" else "alt+Right"})]
        return [(name, with_mods({"coordinate": [action["x"], action["y"]]}))]
    if kind == "double_click":
        return [("double_click", with_mods({"coordinate": [action["x"], action["y"]]}))]
    if kind == "move":
        return [("mouse_move", {"coordinate": [action["x"], action["y"]]})]
    if kind == "drag":
        path = action["path"]
        if len(path) == 2 and not mods:
            return [("left_click_drag", {"start_coordinate": [path[0]["x"], path[0]["y"]],
                                         "coordinate": [path[1]["x"], path[1]["y"]]})]
        calls = [("mouse_move", {"coordinate": [path[0]["x"], path[0]["y"]]}), ("left_mouse_down", {})]
        calls += [("mouse_move", {"coordinate": [p["x"], p["y"]]}) for p in path[1:]]
        return calls + [("left_mouse_up", {})]
    if kind == "scroll":
        calls = []
        for amount, neg, pos in ((action.get("scroll_y", 0), "up", "down"), (action.get("scroll_x", 0), "left", "right")):
            if amount:
                clicks = max(1, round(abs(amount) / PIXELS_PER_WHEEL_CLICK))
                calls.append(("scroll", with_mods({"coordinate": [action["x"], action["y"]],
                                                   "scroll_direction": pos if amount > 0 else neg,
                                                   "scroll_amount": clicks})))
        return calls
    if kind == "keypress":
        return [("key", {"text": "+".join(_key(k) for k in action["keys"])})]
    if kind == "type":
        return [("type", {"text": action["text"]})]
    if kind == "wait":
        return [("wait", {"duration": 1})]
    if kind == "screenshot":
        return []  # every call is answered with a fresh screenshot anyway
    raise ValueError(f"Unknown action type: {kind}")


@dataclass
class OpenAIAgent:
    computer: Computer
    model: str = DEFAULT_MODEL
    effort: str = DEFAULT_EFFORT["openai"]
    max_steps: int = 60
    fast: bool = False  # not used by OpenAI; accepted so the CLI can treat providers alike
    usage: Counter = field(default_factory=Counter)  # tokens so far, for --timings
    spoken: bool = False  # replies are read out loud
    on_text: Callable[[str], None] = print
    on_progress: Callable[[str], None] = print
    on_action: Callable[[str, dict], None] = lambda name, args: None
    approve_safety_check: Callable[[str], bool] = lambda message: False
    client: openai.OpenAI = field(default_factory=openai.OpenAI)
    previous_response_id: str | None = None

    def ask(self, task: str) -> str:
        """Run one user request to completion and return Squawl's last message."""
        self.last_text = ""
        self.computer.new_task()
        try:
            self._loop(task)
        except Stopped:
            # The pending computer call was never answered; start the next turn fresh.
            self.previous_response_id = None
            self._say("Okay, I stopped.")
        return self.last_text

    def _say(self, text: str) -> None:
        self.last_text = text
        self.on_text(split(text)[1])

    def _loop(self, task: str) -> None:
        next_input: Any = [{"role": "user", "content": task}]

        for _ in range(self.max_steps):
            self.computer.shown()
            response = self.client.responses.create(
                model=self.model,
                instructions=system_prompt(self.spoken, self.computer.about),
                tools=[{"type": "computer"}, *_FUNCTIONS],
                input=next_input,
                previous_response_id=self.previous_response_id,
                reasoning={"effort": _EFFORT[self.effort], "summary": "auto"},
            )
            self.previous_response_id = response.id
            count(self.usage, response, "input_tokens", "", "", "output_tokens")

            outputs = []
            for item in response.output:
                data = item.model_dump()
                if data["type"] == "message":
                    for part in data.get("content", []):
                        if part.get("type") == "output_text" and part.get("text"):
                            self._say(part["text"])
                elif data["type"] == "reasoning":
                    for part in data.get("summary") or []:
                        if part.get("text"):
                            self.on_progress(part["text"])
                elif data["type"] == "computer_call":
                    output = self._run_call(data)
                    if output is None:
                        return
                    outputs.append(output)
                elif data["type"] == "function_call":
                    outputs.append(self._run_function(data))

            if response.status not in ("completed", None):
                self._say(f"I stopped: the response status was {response.status}.")
                return
            if not outputs:
                return  # no more actions: done, or Squawl is asking a question
            next_input = outputs

        self._say(f"I stopped after {self.max_steps} steps.")

    def _run_function(self, call: dict[str, Any]) -> dict[str, Any]:
        try:
            if call["name"] not in TOOL_NAMES:
                raise ValueError(f"Unknown tool: {call['name']}")
            args = json.loads(call["arguments"])
        except ValueError as exc:
            text = str(exc)
        else:
            self.on_action(call["name"], args)
            text = self.computer.run(call["name"], args).content[0]["text"]
        return {"type": "function_call_output", "call_id": call["call_id"], "output": text}

    def _run_call(self, call: dict[str, Any]) -> dict[str, Any] | None:
        checks = call.get("pending_safety_checks") or []
        for check in checks:
            if not self.approve_safety_check(check.get("message") or check.get("code") or "safety check"):
                self._say("I stopped at a safety check.")
                return None

        actions = call.get("actions") or ([call["action"]] if call.get("action") else [])
        calls = [c for action in actions for c in translate(action)]
        for name, args in calls:
            self.on_action(name, args)
            result = self.computer.run(name, args)
            if result.is_error:
                self.on_progress(result.content[0].get("text", "action failed"))
                break  # skip the rest of this batch; the screenshot shows where things stand

        shot = self.computer.run("screenshot", {}).content[0]["source"]
        output: dict[str, Any] = {
            "type": "computer_call_output",
            "call_id": call["call_id"],
            "output": {"type": "computer_screenshot", "image_url": f"data:{shot['media_type']};base64,{shot['data']}", "detail": "original"},
        }
        if checks:
            output["acknowledged_safety_checks"] = [{"id": c["id"], "code": c.get("code"), "message": c.get("message")} for c in checks]
        return output
