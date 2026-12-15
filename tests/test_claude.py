from types import SimpleNamespace as NS

import pytest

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
    agent.client.beta.messages.stream = lambda **kw: computer.stop_event.set() or FakeStream(acting)  # you stop it while it thinks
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
    own, member = agent.messages[5]["content"]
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


def test_the_first_look_is_taken_before_asking():
    sent = []
    done = NS(content=[NS(type="text", text="Done.")], stop_reason="end_turn")
    agent = ClaudeAgent(computer=Computer(FakeBackend()), client=FakeClient([]), on_text=lambda t: None)
    agent.client.beta.messages.stream = lambda **kw: sent.append({**kw, "messages": list(kw["messages"])}) or FakeStream(done)
    agent.ask("what's this?")
    agent.ask("and this?")
    request, call, seen, rule = sent[0]["messages"]
    assert rule["role"] == "system" and "report_trick" in rule["content"]
    assert request == {"role": "user", "content": "what's this?"}  # the picture isn't in the user's own words
    assert call["content"][0]["name"] == "screenshot"
    assert seen["content"][0]["tool_use_id"] == call["content"][0]["id"] and seen["content"][0]["toolset_name"] == "computer"
    assert seen["content"][0]["content"][0]["type"] == "image"
    ids = [b["id"] for m in sent[1]["messages"] if m["role"] == "assistant" for b in m["content"] if isinstance(b, dict)]
    assert len(ids) == len(set(ids)) == 2
    assert sent[0]["system"][0]["cache_control"] == {"type": "ephemeral"}
    assert sent[1]["messages"][:4] == sent[0]["messages"]  # history only grows


def test_stopped_before_the_first_look():
    computer = Computer(FakeBackend())
    computer.stop_event.set()
    agent = ClaudeAgent(computer=computer, client=FakeClient([]), on_text=lambda t: None)
    assert agent.ask("go") == "Okay, I stopped."
    assert [m["role"] for m in agent.messages] == ["user"]


def test_steps_after_a_failed_one_are_skipped():
    calls = [NS(type="tool_use", id="t1", name="open_app", input={"name": "Nope"}), tool_use("t2", "type", text="my secret poem"), tool_use("t3", "screenshot")]
    calls[2].input = {}
    done = NS(content=[NS(type="text", text="Done.")], stop_reason="end_turn")
    backend = FakeBackend()
    backend.open_app = lambda name: None
    agent = ClaudeAgent(computer=Computer(backend), client=FakeClient([NS(content=calls, stop_reason="tool_use"), done]), on_text=lambda t: None)
    agent.ask("write a poem")
    opened, typed, seen = agent.messages[5]["content"]
    assert opened["is_error"] and "no app called" in opened["content"][0]["text"]
    assert typed["is_error"] and "Skipped" in typed["content"][0]["text"]
    assert seen["content"][0]["type"] == "image" and "is_error" not in seen  # looking is always fine
    assert not backend.calls


def test_the_warning_rule_follows_every_look_and_nothing_else():
    look = tool_use("t2", "screenshot")
    look.input = {}
    steps = [NS(content=[c], stop_reason="tool_use") for c in (tool_use("t1"), look)]
    done = NS(content=[NS(type="text", text="Done.")], stop_reason="end_turn")
    agent = ClaudeAgent(computer=Computer(FakeBackend()), client=FakeClient([*steps, done]), on_text=lambda t: None)
    agent.ask("go")
    assert [m["role"] for m in agent.messages] == ["user", "assistant", "user", "system", "assistant", "user", "assistant", "user", "system", "assistant"]


def test_asking_again_after_a_failed_request():
    def broken(**kw):
        raise ConnectionError

    done = NS(content=[NS(type="text", text="Done.")], stop_reason="end_turn")
    agent = ClaudeAgent(computer=Computer(FakeBackend()), client=FakeClient([done]), on_text=lambda t: None)
    works, agent.client.beta.messages.stream = agent.client.beta.messages.stream, broken
    with pytest.raises(ConnectionError):
        agent.ask("go")
    agent.client.beta.messages.stream = works
    assert agent.ask("go on") == "Done."
    roles = [m["role"] for m in agent.messages]
    assert all(after == "assistant" for rule, after in zip(roles, roles[1:]) if rule == "system")
