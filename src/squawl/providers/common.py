"""Pieces shared by every model provider."""

from .. import name

SYSTEM_PROMPT = """You are {name}, an assistant that operates the user's computer for them.
You see the screen through screenshots and act with the mouse and keyboard.
Take a screenshot first to see where things are, and after actions whose result matters.
Prefer keyboard shortcuts when they're reliable. When the task is done, say briefly what you did.
If something needs the user's own decision (purchases, sending messages, deleting data,
entering passwords), stop and ask instead of doing it."""


def system_prompt() -> str:
    """The system prompt, with the name the user gave their Squawl."""
    return SYSTEM_PROMPT.format(name=name())


# Squawl's own tools, next to the model's computer tool. `Computer.run` handles them by name.
TOOLS = [{
    "name": "click_points",
    "description": (
        "Click many points in one go, in order. Much faster than separate clicks. Use it when you already "
        "know every position from the last screenshot and no click moves the others: cells in a grid, a list "
        "of checkboxes, dots to paint. Coordinates are pixels in that screenshot. Take a new screenshot "
        "afterwards to check the result."),
    "input_schema": {
        "type": "object",
        "properties": {
            "points": {"type": "array", "description": "Up to 500 [x, y] positions",
                       "items": {"type": "array", "items": {"type": "number"}}},
            "button": {"type": "string", "enum": ["left", "right", "middle"], "description": "Default left"},
        },
        "required": ["points"],
    },
}, {
    "name": "paste_text",
    "description": (
        "Insert text at the cursor in one go, by pasting. Use it for code and anything longer than a line or two: "
        "it's instant, and editors don't re-indent it or add closing brackets the way they do while typing. "
        "Click into the right field first, and check the result with a screenshot."),
    "input_schema": {
        "type": "object",
        "properties": {"text": {"type": "string", "description": "The exact text to insert"}},
        "required": ["text"],
    },
}]
TOOL_NAMES = {tool["name"] for tool in TOOLS}
