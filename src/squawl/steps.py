"""A short way to say what to do: one step to a line, like "click 425 181" or "type Hello".

Saying the same with a separate tool call for each step takes about three times as many tokens, and describing all
those tools takes thousands more before anything has happened. Fewer words are cheaper, and quicker to write.
Every line becomes an ordinary action for Computer.run, so asking first and all the checks stay as they are.
"""

from __future__ import annotations

from typing import Any

TOOL = {
    "name": "do",
    "description": """Use the computer. One step to a line, done in order. Positions are pixels in the last picture.
click X Y (also double_click, right_click, middle_click, triple_click; add shift, ctrl or cmd at the end to hold it)
press NAME: click the button, link, file or field with exactly this name
choose X Y OPTION: pick from the dropdown at X Y, by the option's whole text. Always use this for dropdowns
type TEXT: the rest of the line. \\n is Return
paste: for code and anything longer than a line. Put the text on the lines below it, then a line with only END
key COMBO [TIMES]: like ctrl+s, Tab 3, Return
scroll X Y up|down|left|right AMOUNT
drag X Y X Y
down X Y, move X Y, up: hold the mouse button and draw
dots X Y X Y ...: click many places quickly
open APP: open it or bring it to the front
wait SECONDS: for something that has to load
look [X Y X Y]: get a picture of the screen, or a close-up of that part
read: get the front window's contents in words
If a step fails, the ones after it aren't done.""",
    "input_schema": {"type": "object", "properties": {"steps": {"type": "string"}}, "required": ["steps"]},
    "eager_input_streaming": True,
}

CLICKS = ("click", "double_click", "right_click", "middle_click", "triple_click")
PLAIN = {"look": "screenshot", "read": "read_window", "up": "left_mouse_up"}


def split(text: str, whole: bool) -> list[str]:
    """The steps in this text. A pasted block is one step, with its text. Unless it's the `whole` text, the last
    one may not be finished, so it's left out."""
    lines, found, i = text.split("\n"), [], 0
    while i < len(lines):
        verb, _, rest = lines[i].strip().partition(" ")
        if verb == "paste":
            end = next((j for j in range(i + 1, len(lines) if whole else len(lines) - 1) if lines[j].strip() == "END"), None)
            if end is not None:
                found.append("\n".join(["paste", *([rest] if rest else []), *lines[i + 1:end]]))
                i = end + 1
                continue
            if not whole:
                return found
            if not rest:  # END was forgotten: the rest is the text
                return [*found, "\n".join(["paste", *lines[i + 1:]])]
        if whole or i < len(lines) - 1:
            found.append(lines[i])
        i += 1
    return found


def _text(s: str) -> str:
    out, i = [], 0
    while i < len(s):
        pair = s[i:i + 2]
        if pair in ("\\n", "\\t", "\\\\"):
            out.append({"\\n": "\n", "\\t": "\t", "\\\\": "\\"}[pair])
            i += 2
        else:
            out.append(s[i])
            i += 1
    return "".join(out)


def _numbers(words: list[str], count: int) -> list[float]:
    if len(words) < count:
        raise ValueError(f"needs {count} numbers")
    return [float(w.strip(",()[]")) for w in words[:count]]


def parse(line: str) -> list[tuple[str, dict[str, Any]]]:
    """The actions one line stands for. ValueError says what's wrong with it."""
    if line.startswith("paste\n"):
        return [("paste_text", {"text": line[6:]})]
    verb, _, rest = line.strip().partition(" ")
    words = rest.split()
    if verb in CLICKS:
        a: dict[str, Any] = {"coordinate": _numbers(words, 2)}
        return [("left_click" if verb == "click" else verb, a | ({"text": "+".join(words[2:])} if words[2:] else {}))]
    if verb == "press" and rest:
        return [("click_element", {"name": rest.strip().strip('"')})]
    if verb == "type" and rest:
        return [("type", {"text": _text(rest)})]
    if verb == "paste" and rest:  # on one line, so written like "type"
        return [("paste_text", {"text": _text(rest)})]
    if verb == "key" and words:
        return [("key", {"text": words[0]} | ({"repeat": int(words[1])} if len(words) > 1 else {}))]
    if verb == "scroll":
        x, y = _numbers(words, 2)
        if len(words) < 3 or words[2] not in ("up", "down", "left", "right"):
            raise ValueError("needs a direction: up, down, left or right")
        return [("scroll", {"coordinate": [x, y], "scroll_direction": words[2], "scroll_amount": int(words[3]) if len(words) > 3 else 5})]
    if verb == "choose":
        if len(words) < 3:
            raise ValueError("needs a position and an option")
        return [("choose", {"coordinate": _numbers(words, 2), "option": rest.split(None, 2)[2].strip()})]
    if verb == "drag":
        n = _numbers(words, 4)
        return [("left_click_drag", {"start_coordinate": n[:2], "coordinate": n[2:]})]
    if verb in ("move", "down"):
        to = [("mouse_move", {"coordinate": _numbers(words, 2)})] if words else []
        return to + ([("left_mouse_down", {})] if verb == "down" else [])
    if verb == "dots":
        n = _numbers(words, len(words) // 2 * 2)
        return [("click_points", {"points": [[x, y] for x, y in zip(n[::2], n[1::2])]})]
    if verb == "open" and rest:
        return [("open_app", {"name": rest.strip()})]
    if verb == "wait":
        return [("wait", {"duration": _numbers(words, 1)[0]})]
    if verb == "look" and words:
        return [("zoom", {"region": _numbers(words, 4)})]
    if verb in PLAIN:
        return [(PLAIN[verb], {})]
    raise ValueError("isn't a step")
