"""The short way to say what to do."""

from types import SimpleNamespace as NS

import pytest
from test_claude import FakeClient, FakeStream
from test_computer import FakeBackend

from squawl.computer import Computer
from squawl.providers.claude import TOOLS, ClaudeAgent
from squawl.steps import TOOL, parse, split


@pytest.mark.parametrize("line, actions", [
    ("click 425 181", [("left_click", {"coordinate": [425, 181]})]),
    ("double_click 5 6 ctrl+shift", [("double_click", {"coordinate": [5, 6], "text": "ctrl+shift"})]),
    ("press Sign up", [("click_element", {"name": "Sign up"})]),
    ("type  two  spaces\\n", [("type", {"text": " two  spaces\n"})]),
    (r"type C:\\new", [("type", {"text": "C:\\new"})]),
    ("paste\ndef f():\n\treturn 1\\n", [("paste_text", {"text": "def f():\n\treturn 1\\n"})]),
    ("paste def f():\\n\\treturn 1", [("paste_text", {"text": "def f():\n\treturn 1"})]),
    ("choose 5 6 Next Thursday", [("choose", {"coordinate": [5, 6], "option": "Next Thursday"})]),
    ("key Tab 3", [("key", {"text": "Tab", "repeat": 3})]),
    ("scroll 7 8 down", [("scroll", {"coordinate": [7, 8], "scroll_direction": "down", "scroll_amount": 5})]),
    ("drag 1 2 3 4", [("left_click_drag", {"start_coordinate": [1, 2], "coordinate": [3, 4]})]),
    ("down 5 6", [("mouse_move", {"coordinate": [5, 6]}), ("left_mouse_down", {})]),
    ("dots 1 2 3 4", [("click_points", {"points": [[1, 2], [3, 4]]})]),
    ("open Google Chrome", [("open_app", {"name": "Google Chrome"})]),
    ("look", [("screenshot", {})]), ("look 1 2 3 4", [("zoom", {"region": [1, 2, 3, 4]})]), ("read", [("read_window", {})]),
])
def test_lines(line, actions):
    assert parse(line) == actions


def test_a_pasted_block_is_one_step():
    text = "key cmd+a\npaste\nDear Mr. Okafor,\n\nkey lime pie!\nEND\nkey Return"
    block = "paste\nDear Mr. Okafor,\n\nkey lime pie!"
    assert split(text, whole=True) == ["key cmd+a", block, "key Return"]
    for i in range(len(text) + 1):  # however it arrives, nothing comes early or twice
        so_far = split(text[:i], whole=False)
        assert so_far == ["key cmd+a", block, "key Return"][:len(so_far)]
    assert split("paste one line\nkey Return", whole=True) == ["paste one line", "key Return"]
    assert split("paste Dear A,\nHello\nEND", whole=True) == ["paste\nDear A,\nHello"]
    assert split("paste\na\nb", whole=True) == ["paste\na\nb"]


@pytest.mark.parametrize("line", ["jump", "click 5", "scroll 1 2 sideways", "wait", "choose 1 2", "click five six", "type"])
def test_lines_that_make_no_sense(line):
    with pytest.raises(ValueError):
        parse(line)


def test_every_word_in_the_instructions_is_understood():
    for line in TOOL["description"].splitlines()[1:-1]:
        verb = line.split()[0].strip(":,")
        example = {"press": "press X", "type": "type X", "paste": "paste X", "key": "key a", "open": "open X", "wait": "wait 1", "choose": "choose 1 2 X",
                   "scroll": "scroll 1 2 up"}.get(verb, verb + " 1 2 3 4")
        assert parse(example), verb


def do(text, pieces=None):
    """A `do` call, arriving in pieces."""
    class Stream(FakeStream):
        def __iter__(self):
            for piece in pieces or []:
                yield NS(type="input_json", snapshot={"steps": piece})
                self.after.append(len(self.backend.calls))
            yield from super().__iter__()
    call = NS(type="tool_use", id="t1", name="do", input={"steps": text})
    return Stream, NS(content=[call], stop_reason="tool_use")


def run(text, pieces=None, **kw):
    Stream, acting = do(text, pieces)
    done = NS(content=[NS(type="text", text="Done.")], stop_reason="end_turn")
    backend = FakeBackend()
    Stream.backend, Stream.after = backend, []
    computer = Computer(backend, **kw)
    computer.gap = 0
    agent = ClaudeAgent(computer=computer, client=FakeClient([]), on_text=lambda t: None)
    queue = [Stream(acting), FakeStream(done)]
    agent.client.beta.messages.stream = lambda **k: agent.sent.append(k) or queue.pop(0)
    agent.sent = []
    agent.ask("go")
    return agent, backend, Stream.after


def test_each_line_is_done_once_and_as_soon_as_it_is_complete():
    text = "click 5 5\ntype hi\nkey Return"
    agent, backend, after = run(text, ["click 5", "click 5 5\nty", "click 5 5\ntype hi\nkey Ret", text])
    assert after == [0, 2, 3, 3]  # move and click, then the typing
    assert [c[0] for c in backend.calls] == ["move", "click", "type", "key"] and backend.calls[-1][1] == "Return"
    assert agent.sent[0]["tools"] == TOOLS
    assert agent.messages[-2]["content"][0]["content"] == [{"type": "text", "text": "Done."}]


def test_after_a_failed_line_nothing_more_is_done_and_the_model_hears_which():
    agent, backend, _ = run("click 5 5\njump\ntype hi")
    result = next(m for m in reversed(agent.messages) if m["role"] == "user")["content"][0]
    assert "Step 2 ('jump')" in result["content"][0]["text"] and result["content"][-1]["type"] == "image"
    assert [c[0] for c in backend.calls] == ["move", "click"]


def test_pictures_come_back_and_every_line_still_asks_first():
    asked = []
    agent, _, _ = run("look\nclick 5 5\nlook 0 0 50 50", confirm=lambda name, args: asked.append(name) or True)
    result = next(m for m in reversed(agent.messages) if m["role"] == "user")["content"][0]
    assert [c["type"] for c in result["content"]] == ["image", "image"]
    assert asked == ["left_click"]


def test_no_for_one_line_stops_the_rest():
    agent, backend, _ = run("click 5 5\ntype hi", confirm=lambda name, args: False)
    result = next(m for m in reversed(agent.messages) if m["role"] == "user")["content"][0]
    assert not backend.calls and "declined" in result["content"][0]["text"]
