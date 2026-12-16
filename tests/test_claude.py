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

    def __iter__(self):
        for block in self.message.content:
            yield NS(type="content_block_start", content_block=None)
            yield NS(type="content_block_stop", content_block=block)

    def get_final_message(self):
        return self.message


class FakeClient:
    def __init__(self, messages):
        self.queue = list(messages)
        self.beta = NS(messages=NS(stream=lambda **kw: FakeStream(self.queue.pop(0))))


def do(i, steps="click 5 5"):
    return NS(type="tool_use", id=i, name="do", input={"steps": steps})


def test_returns_the_final_reply():
    done = NS(content=[NS(type="text", text="All done.")], stop_reason="end_turn")
    agent = ClaudeAgent(computer=Computer(FakeBackend()), client=FakeClient([done]), on_text=lambda t: None)
    assert agent.ask("hi") == "All done."


def test_stop_mid_task_keeps_history_valid():
    computer = Computer(FakeBackend())
    acting = NS(content=[do("t1"), do("t2")], stop_reason="tool_use")
    agent = ClaudeAgent(computer=computer, client=FakeClient([acting]), on_text=lambda t: None)
    agent.client.beta.messages.stream = lambda **kw: computer.stop_event.set() or FakeStream(acting)  # you stop it while it thinks
    assert agent.ask("click things") == "Okay, I stopped."
    last = agent.messages[-1]
    assert last["role"] == "user"
    assert [r["tool_use_id"] for r in last["content"]] == ["t1", "t2"]  # every open call is answered


def test_tokens_are_added_up():
    used = NS(input_tokens=100, cache_read_input_tokens=2000, cache_creation_input_tokens=None, output_tokens=30)
    acting = NS(content=[do("t1")], stop_reason="tool_use", usage=used)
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
    assert call["content"][0]["input"] == {"steps": "look"}
    assert seen["content"][0]["tool_use_id"] == call["content"][0]["id"]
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


def test_after_a_failed_step_nothing_more_is_done_and_the_model_sees_the_screen():
    calls = [do("t1", "open Nope\ntype my secret poem"), do("t2", "type more"), NS(type="tool_use", id="t3", name="nonsense", input={})]
    done = NS(content=[NS(type="text", text="Done.")], stop_reason="end_turn")
    backend = FakeBackend()
    backend.open_app = lambda name: None
    agent = ClaudeAgent(computer=Computer(backend), client=FakeClient([NS(content=calls, stop_reason="tool_use"), done]), on_text=lambda t: None)
    agent.ask("write a poem")
    first, second, third = next(m for m in reversed(agent.messages) if m["role"] == "user")["content"]
    assert "is_error" not in first  # an error can't hold a picture
    assert "Step 1 ('open Nope')" in first["content"][0]["text"] and "no app called" in first["content"][0]["text"]
    assert first["content"][-1]["type"] == "image"
    assert second["is_error"] and third["is_error"] and "Not executed" in second["content"][0]["text"]
    assert not backend.calls


def test_an_unknown_tool_is_an_error():
    calls = [NS(type="tool_use", id="t1", name="nonsense", input={})]
    done = NS(content=[NS(type="text", text="Done.")], stop_reason="end_turn")
    agent = ClaudeAgent(computer=Computer(FakeBackend()), client=FakeClient([NS(content=calls, stop_reason="tool_use"), done]), on_text=lambda t: None)
    agent.ask("go")
    assert agent.messages[-2]["content"][0]["is_error"]


def test_the_warning_rule_follows_every_look_and_nothing_else():
    steps = [NS(content=[c], stop_reason="tool_use") for c in (do("t1"), do("t2", "look"))]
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


def test_steps_are_done_while_the_model_is_still_writing():
    backend, seen = FakeBackend(), []

    class Slow(FakeStream):
        def __iter__(self):
            for event in super().__iter__():
                yield event
                seen.append(len([c for c in backend.calls if c[0] == "click"]))

    acting = NS(content=[do("t1"), do("t2")], stop_reason="tool_use")
    done = NS(content=[NS(type="text", text="Done.")], stop_reason="end_turn")
    agent = ClaudeAgent(computer=Computer(backend), client=FakeClient([acting, done]), on_text=lambda t: None)
    agent.client.beta.messages.stream = lambda **kw: Slow(agent.client.queue.pop(0))
    agent.ask("click twice")
    assert seen[:4] == [0, 1, 1, 2]  # the first click came before the second was written


def test_stopping_halfway_does_no_more_steps_and_keeps_the_whole_answer():
    backend = FakeBackend()
    computer = Computer(backend)
    backend.click = lambda *a: backend.calls.append(("click",)) or computer.stop_event.set()
    acting = NS(content=[do("t1"), do("t2"), do("t3")], stop_reason="tool_use")
    agent = ClaudeAgent(computer=computer, client=FakeClient([acting]), on_text=lambda t: None)
    assert agent.ask("click") == "Okay, I stopped."
    assert backend.calls.count(("click",)) == 1
    assert len(agent.messages[-2]["content"]) == 3 and len(agent.messages[-1]["content"]) == 3


def test_when_another_model_takes_over_halfway_only_its_steps_go_back():
    content = [NS(type="thinking", thinking=""), NS(type="text", text="Hm."), do("t1"), NS(type="fallback"), NS(type="thinking", thinking=""), do("t2")]
    done = NS(content=[NS(type="text", text="Done.")], stop_reason="end_turn")
    agent = ClaudeAgent(computer=Computer(FakeBackend()), client=FakeClient([NS(content=content, stop_reason="tool_use"), done]), on_text=lambda t: None)
    agent.ask("click")
    answer, results = agent.messages[-3]["content"], agent.messages[-2]["content"]
    assert [b.type for b in answer] == ["text", "fallback", "thinking", "tool_use"]
    assert [r.get("tool_use_id") for r in results] == ["t2", None] and "already been done" in results[1]["text"]
