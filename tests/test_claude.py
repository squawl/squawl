from types import SimpleNamespace as NS

from squawl.computer import Computer
from squawl.providers.claude import ClaudeAgent
from test_computer import FakeBackend


class FakeStream:
    def __init__(self, message):
        self.message = message

    def __enter__(self):
        return self

    def __exit__(self, *a):
        return False

    def get_final_message(self):
        return self.message


class FakeClient:
    def __init__(self, messages):
        self.queue = list(messages)
        self.beta = NS(messages=NS(stream=lambda **kw: FakeStream(self.queue.pop(0))))


def tool_use(i, name="left_click", **inp):
    return NS(type="tool_use", id=i, name=name, input=inp or {"coordinate": [5, 5]}, toolset_name="computer")


def test_returns_the_final_reply():
    done = NS(content=[NS(type="text", text="All done.")], stop_reason="end_turn")
    agent = ClaudeAgent(computer=Computer(FakeBackend()), client=FakeClient([done]), on_text=lambda t: None)
    assert agent.ask("hi") == "All done."


def test_stop_mid_task_keeps_history_valid():
    computer = Computer(FakeBackend())
    acting = NS(content=[tool_use("t1"), tool_use("t2")], stop_reason="tool_use")
    agent = ClaudeAgent(computer=computer, client=FakeClient([acting]), on_text=lambda t: None)
    computer.stop_event.set()
    assert agent.ask("click things") == "Okay, I stopped."
    last = agent.messages[-1]
    assert last["role"] == "user"
    assert [r["tool_use_id"] for r in last["content"]] == ["t1", "t2"]  # every open call is answered


def test_own_tool_results_do_not_name_the_toolset():
    call = NS(type="tool_use", id="t1", name="click_points", input={"points": [[5, 5], [9, 9]]})
    acting = NS(content=[call, tool_use("t2")], stop_reason="tool_use")
    done = NS(content=[NS(type="text", text="Done.")], stop_reason="end_turn")
    backend = FakeBackend()
    agent = ClaudeAgent(computer=Computer(backend), client=FakeClient([acting, done]), on_text=lambda t: None)
    agent.ask("click things")
    own, member = agent.messages[2]["content"]
    assert "toolset_name" not in own and "is_error" not in own
    assert member["toolset_name"] == "computer"
    assert len([c for c in backend.calls if c[0] == "click"]) == 3


def test_tokens_are_added_up():
    used = NS(input_tokens=100, cache_read_input_tokens=2000, cache_creation_input_tokens=None, output_tokens=30)
    acting = NS(content=[tool_use("t1")], stop_reason="tool_use", usage=used)
    done = NS(content=[NS(type="text", text="Done.")], stop_reason="end_turn", usage=used)
    agent = ClaudeAgent(computer=Computer(FakeBackend()), client=FakeClient([acting, done]), on_text=lambda t: None)
    agent.ask("go")
    assert dict(agent.usage) == {"calls": 2, "in": 200, "cached": 4000, "written": 0, "out": 60}
