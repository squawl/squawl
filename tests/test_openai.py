from types import SimpleNamespace

from squawl.computer import Computer
from squawl.providers.gpt import OpenAIAgent, translate

from test_computer import FakeBackend


def test_click_with_modifiers():
    assert translate({"type": "click", "button": "left", "x": 10, "y": 20, "keys": ["CTRL", "SHIFT"]}) == [
        ("left_click", {"coordinate": [10, 20], "text": "ctrl+shift"})
    ]


def test_right_and_wheel_click():
    assert translate({"type": "click", "button": "right", "x": 1, "y": 2})[0][0] == "right_click"
    assert translate({"type": "click", "button": "wheel", "x": 1, "y": 2})[0][0] == "middle_click"


def test_keypress_maps_key_names():
    assert translate({"type": "keypress", "keys": ["CTRL", "S"]}) == [("key", {"text": "ctrl+s"})]
    assert translate({"type": "keypress", "keys": ["ENTER"]}) == [("key", {"text": "Return"})]
    assert translate({"type": "keypress", "keys": ["F5"]}) == [("key", {"text": "F5"})]


def test_scroll_pixels_become_wheel_clicks():
    calls = translate({"type": "scroll", "x": 5, "y": 6, "scroll_x": 0, "scroll_y": -300})
    assert calls == [("scroll", {"coordinate": [5, 6], "scroll_direction": "up", "scroll_amount": 3})]


def test_two_point_drag_and_path_drag():
    two = translate({"type": "drag", "path": [{"x": 0, "y": 0}, {"x": 9, "y": 9}]})
    assert two == [("left_click_drag", {"start_coordinate": [0, 0], "coordinate": [9, 9]})]
    many = translate({"type": "drag", "path": [{"x": 0, "y": 0}, {"x": 5, "y": 5}, {"x": 9, "y": 9}]})
    assert [c[0] for c in many] == ["mouse_move", "left_mouse_down", "mouse_move", "mouse_move", "left_mouse_up"]


class _Item:
    def __init__(self, data):
        self._data = data

    def model_dump(self):
        return self._data


class FakeOpenAI:
    """Replays canned Responses API outputs and records what Squawl sends."""

    def __init__(self, outputs):
        self.outputs, self.requests = list(outputs), []
        self.responses = SimpleNamespace(create=self._create)

    def _create(self, **kwargs):
        self.requests.append(kwargs)
        n = len(self.requests)
        return SimpleNamespace(id=f"resp_{n}", status="completed", output=[_Item(d) for d in self.outputs.pop(0)])


def test_agent_loop_runs_actions_and_returns_screenshots():
    client = FakeOpenAI([
        [{"type": "computer_call", "call_id": "c1", "pending_safety_checks": [],
          "actions": [{"type": "click", "button": "left", "x": 100, "y": 50}, {"type": "type", "text": "hi"}]}],
        [{"type": "message", "content": [{"type": "output_text", "text": "Done."}]}],
    ])
    backend = FakeBackend(1280, 800)
    said = []
    agent = OpenAIAgent(computer=Computer(backend), client=client, on_text=said.append, on_progress=lambda t: None)
    agent.ask("say hi")

    assert ("type", "hi") in backend.calls
    second = client.requests[1]
    assert second["previous_response_id"] == "resp_1"
    out = second["input"][0]
    assert out["type"] == "computer_call_output" and out["call_id"] == "c1"
    assert out["output"]["image_url"].startswith("data:image/png;base64,")
    assert said == ["Done."]


def test_declined_safety_check_stops():
    client = FakeOpenAI([[{"type": "computer_call", "call_id": "c1", "actions": [{"type": "type", "text": "x"}],
                           "pending_safety_checks": [{"id": "s1", "code": "malicious_instructions", "message": "?"}]}]])
    backend = FakeBackend()
    agent = OpenAIAgent(computer=Computer(backend), client=client, on_text=lambda t: None,
                        approve_safety_check=lambda m: False)
    agent.ask("x")
    assert backend.calls == [] and len(client.requests) == 1
