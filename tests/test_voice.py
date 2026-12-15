import queue
import threading
import time

import numpy as np
import pytest

from squawl.computer import Computer, Stopped
from squawl import phrases
from squawl.pace import PACES
from squawl.presence import Presence
from squawl.session import Session
from squawl.voice.addressed import check
from squawl.voice.listen import RATE, FRAME, segment
from squawl.voice import say
from test_computer import FakeBackend


# ---- Who is this for? ------------------------------------------------------------------------------
@pytest.mark.parametrize("heard,request_", [
    ("Hey Squawl, open Firefox.", "open Firefox."),
    ("squawl what's the weather", "what's the weather"),
    ("Okay Squawl. Draw a cat", "Draw a cat"),
    ("Hey Squall, turn it up", "turn it up"),  # how speech recognition usually writes it
    ("Squawk, stop.", "stop."),
    ("Hey school, open the browser.", "open the browser."),
    ("Hey Squawl", ""),
])
def test_name_means_its_for_squawl(heard, request_):
    assert check(heard) == (True, request_)


def test_name_later_in_the_sentence():
    assert check("Can you book a table, Squawl?") == (True, "Can you book a table, Squawl?")


def test_other_talk_is_not_the_name():
    assert check("Want to grab dinner at seven?")[0] is False
    assert check("squallsy night?")[0] is False  # the name inside a word isn't the name
    assert check("I'm going to school tomorrow.")[0] is False  # "school" only counts after "hey"


# ---- The conversation ------------------------------------------------------------------------------
class Recorder(Presence):
    def __init__(self):
        self.states, self.heard_log = [], []

    def state(self, name, text=""):
        self.states.append(name)

    def heard(self, text, addressed):
        self.heard_log.append((text, addressed))


class FakeAgent:
    def __init__(self, reply="Done.", delay=0.0):
        self.asked, self.reply, self.delay = [], reply, delay

    def ask(self, text):
        self.asked.append(text)
        time.sleep(self.delay)
        return self.reply


class FakeListener:
    def __init__(self):
        self.paused = threading.Event()
        self.forced = self.hearing = False
        self.opened = 0

    def open(self):
        self.opened += 1

    def take_forced(self):
        f, self.forced = self.forced, False
        return f


def make(judge=None, delay=0.0):
    agent, rec = FakeAgent(delay=delay), Recorder()
    s = Session(agent, Computer(FakeBackend()), rec, listener=FakeListener(), judge=judge, log=lambda t: None)
    return s, agent, rec


_sleep = time.sleep  # some tests turn time.sleep off; waiting here must still wait


def settle(s):
    for _ in range(100):
        if not s.busy.is_set():
            break
        _sleep(0.02)
    _sleep(0.05)


def test_hey_squawl_runs_the_request(monkeypatch):
    monkeypatch.setattr("squawl.session.time.sleep", lambda s: None)
    s, agent, rec = make()
    s.hear("Hey Squawl, open the terminal")
    settle(s)
    assert agent.asked == ["open the terminal"]
    assert rec.states[:2] == ["thinking", "speaking"]
    assert s.followup_until > time.monotonic()


def test_talking_to_someone_else_is_ignored():
    s, agent, rec = make()
    s.hear("Want to grab dinner at seven?")
    assert agent.asked == [] and rec.states == ["ignored"] and rec.heard_log == [("Want to grab dinner at seven?", False)]


def test_followup_uses_the_judge(monkeypatch):
    monkeypatch.setattr("squawl.session.time.sleep", lambda s: None)
    verdicts = iter([False, True])
    s, agent, rec = make(judge=lambda heard, context: next(verdicts))
    s.followup_until = time.monotonic() + 5
    s.hear("dinner at seven?")
    s.hear("yes please")
    settle(s)
    assert agent.asked == ["yes please"]


def test_push_to_talk_needs_no_name(monkeypatch):
    monkeypatch.setattr("squawl.session.time.sleep", lambda s: None)
    s, agent, rec = make()
    s.listener.forced = True
    s.hear("open the files app")
    settle(s)
    assert agent.asked == ["open the files app"]


def test_just_the_name_wakes_squawl():
    s, agent, rec = make()
    s.hear("Hey Squawl")
    assert agent.asked == [] and rec.states == ["wake"]


def test_squawl_stop_while_busy():
    s, agent, rec = make(delay=0.3)
    s.hear("Squawl, download the report")
    time.sleep(0.05)
    s.hear("Squawl, stop")
    assert s.computer.stop_event.is_set()
    assert "oops" in rec.states


# ---- Stopping and hiding -----------------------------------------------------------------------------
class HidingPresence(Presence):
    def __init__(self):
        self.hidden_count, self.actions = 0, []

    def hidden(self):
        from contextlib import contextmanager

        @contextmanager
        def cm():
            self.hidden_count += 1
            yield
        return cm()

    def action(self, name, point):
        self.actions.append((name, point))


def test_screenshots_hide_squawl_and_actions_report_the_target():
    p = HidingPresence()
    c = Computer(FakeBackend(), presence=p)
    c.run("screenshot", {})
    c.run("left_click", {"coordinate": [100, 50]})
    assert p.hidden_count == 1
    assert p.actions == [("left_click", c._to_screen([100, 50]))]


def test_stop_event_stops_the_next_action():
    c = Computer(FakeBackend())
    c.stop_event.set()
    with pytest.raises(Stopped):
        c.run("left_click", {"coordinate": [1, 1]})


# ---- Listening -------------------------------------------------------------------------------------
def test_segment_cuts_speech_out_of_silence():
    class L:
        paused = threading.Event()
        _closed = threading.Event()
        level = deaf_until = 0.0

    frames = queue.Queue()
    rng = np.random.default_rng(0)
    def quiet(n):
        return [rng.normal(0, 0.001, FRAME).astype("float32") for _ in range(n)]
    loud = [(0.2 * np.sin(np.arange(FRAME) / 5)).astype("float32") for _ in range(40)]  # 1.2 s "speech"
    for f in quiet(30) + loud + quiet(40):
        frames.put(f)
    listener = L()
    out = []
    for audio in segment(frames, listener):
        out.append(audio)
        listener._closed.set()
    assert len(out) == 1
    assert 1.0 < len(out[0]) / RATE < 2.6


# ---- Background awareness ----------------------------------------------------------------------------
def test_ink_follows_the_background():
    from squawl.overlay import ink_for

    dark = np.full((10, 10, 3), 20, np.uint8)
    light = np.full((10, 10, 3), 235, np.uint8)
    mid = np.full((10, 10, 3), 132, np.uint8)
    busy = np.zeros((10, 10, 3), np.uint8)
    busy[::2] = 255
    assert ink_for(dark) == "silver"
    assert ink_for(light) == "black"
    assert ink_for(mid) == "plate"
    assert ink_for(busy) == "plate"


def test_pointing_words_add_the_pointer_position():
    s, agent, rec = make()
    s.computer.backend.cursor_position = lambda: (1280, 720)
    note = s.pointing_note("what's this?")
    x, y = s.computer._to_view(1280, 720)
    assert f"x={x}, y={y}" in note
    assert s.pointing_note("open the terminal") == ""


def test_pick_mic_skips_virtual_devices(monkeypatch):
    import squawl.voice.listen as L

    srcs = ["alsa_input.pci-0000_00_1f.3.analog-stereo", "alsa_input.platform-snd_aloop.0.3.analog-stereo",
            "alsa_input.usb-046d_Brio_100.mono-fallback"]
    monkeypatch.setattr(L, "_sources", lambda: (srcs, srcs[1]))  # default is the loopback
    assert L.pick_mic() == srcs[2]  # a real mic, USB first
    assert L.pick_mic("pci") == srcs[0]  # SQUAWL_MIC picks by name
    monkeypatch.setattr(L, "_sources", lambda: (srcs, srcs[0]))
    assert L.pick_mic() == srcs[0]  # a real default is used as is


def test_confirm_by_voice(monkeypatch):
    monkeypatch.setattr("squawl.session.time.sleep", lambda s: None)
    s, agent, rec = make()
    results = []
    for said in ["Yes", "no thanks", "Squawl, yes to all"]:
        t = threading.Thread(target=lambda: results.append(s.confirm("left_click", {"coordinate": [1, 1]})))
        t.start()
        assert s.awaiting.wait(2)
        s.hear(said)  # the microphone's next sentence is the answer, no name needed
        t.join(2)
    assert results == [True, "no thanks", True]
    assert s.confirm("type", {"text": "hi"}) is True  # "yes to all" covers the rest of the request


def test_no_answer_means_no(monkeypatch):
    monkeypatch.setattr("squawl.session.ANSWER_SECONDS", 0.05)
    s, agent, rec = make()
    assert s.confirm("key", {"text": "ctrl+w"}) == ""
    assert "asking" in rec.states


@pytest.mark.parametrize("heard,meant,request_", [
    ("Hey Pixel, open Firefox.", True, "open Firefox."),
    ("hey pixle what's the weather", True, "what's the weather"),  # near-miss after "hey"
    ("Thanks, Pixel.", True, "Thanks, Pixel."),
    ("Hey Squawl, open the browser.", True, "open the browser."),  # the original name still works
    ("Pixelated photos again.", False, "Pixelated photos again."),  # the name inside a word isn't it
    ("Hey Peter, want dinner?", False, "Hey Peter, want dinner?"),  # another name isn't it
])
def test_custom_name(monkeypatch, heard, meant, request_):
    monkeypatch.setenv("SQUAWL_NAME", "Pixel")
    assert check(heard) == (meant, request_)


def test_custom_name_in_prompts(monkeypatch):
    from squawl.providers import JUDGE_PROMPT
    from squawl.providers.common import system_prompt

    monkeypatch.setenv("SQUAWL_NAME", "  Mister   Blue ")
    assert system_prompt().startswith("You are Mister Blue,")
    assert check("Hey Mister Blue, lights off") == (True, "lights off")
    assert "named Mister Blue" in JUDGE_PROMPT.format(name="Mister Blue", context="", heard="")


@pytest.mark.parametrize("said,ok,trust", [
    ("yes", True, False), ("Yes please.", True, False), ("sure, go for it", True, False), ("okay", True, False),
    ("keep going", True, True), ("yes to all", True, True), ("just do it", True, True), ("Dont ask me again", True, True),
    ("sure, don't ask again", True, True), ("go ahead and finish it", True, True), ("until it\u2019s done", True, True),
    # Not a clear yes, so a no. These contain words that mean yes.
    ("wait, don't click everything", False, False), ("that's all wrong", False, False), ("not at all", False, False),
    ("okay wait", False, False), ("ok no", False, False), ("yes but the other one", False, False), ("go away", False, False),
    ("just do it later", False, False), ("no thanks", False, False), ("stop", False, False), ("what?", False, False), ("", False, False),
])
def test_only_a_clear_yes_is_a_yes(said, ok, trust):
    assert phrases.parse_answer(said) == (ok, trust)


@pytest.mark.parametrize("request_,quiet", [
    ("tidy up, don't ask", True), ("Don't ask, tidy up", True), ("tidy up without asking me please", True),
    ("don't ask Bob, email Ann instead", False), ("book it without asking for a receipt", False), ("reply on your own letterhead", False),
])
def test_no_asking_must_be_about_squawl(request_, quiet):
    assert phrases.no_asking(request_) is quiet


def test_phrases_stay_fast_on_long_text():
    t = time.perf_counter()
    assert phrases.parse_answer("yes ok " * 5000 + "x") == (False, False)
    assert time.perf_counter() - t < 1


def test_a_request_that_mentions_a_command_is_still_a_request():
    s, agent, rec = quick()
    s.busy.set()
    for said in ("remind Bob to ask me about lunch", "write it in French and just do it neatly"):
        s.hear("Squawl, " + said)
    assert len(s.queued) == 2 and s.trust_task is False


def test_the_model_hears_why_you_declined():
    s, agent, rec = quick()
    s.computer.confirm = s.confirm
    result = []
    t = threading.Thread(target=lambda: result.append(s.computer.run("left_click", {"coordinate": [5, 5]})))
    t.start()
    assert wait_for(s.awaiting.is_set)
    s.hear("no, the blue button")
    t.join(3)
    assert result[0].is_error and "no, the blue button" in result[0].content[0]["text"]
    assert s.computer.backend.calls == []


def test_request_can_skip_asking(monkeypatch):
    monkeypatch.setattr("squawl.session.time.sleep", lambda s: None)
    s, agent, rec = make()
    seen = []
    agent.ask = lambda text: seen.append(s.confirm("left_click", {})) or "Done."
    s.ask("tidy my desktop, don't ask")
    assert seen == [True]  # no question asked
    agent.ask = lambda text: seen.append(s.trust_task) or "Done."
    s.ask("tidy my desktop")
    assert seen[-1] is False  # the next request asks again


def test_keep_going_and_ask_me_mid_task(monkeypatch):
    monkeypatch.setattr("squawl.session.time.sleep", lambda s: None)
    s, agent, rec = make()
    s.busy.set()
    s.hear("Squawl, keep going")
    assert s.trust_task is True
    assert s.confirm("type", {"text": "hi"}) is True
    s.hear("Squawl, ask me first")
    assert s.trust_task is False


def test_requests_made_while_busy_run_next():
    s, agent, rec = make(delay=0.2)
    s.reply = lambda text: None  # skip the speech bubble pause
    s.hear("Hey Squawl, open the browser")
    time.sleep(0.05)
    s.hear("Hey Squawl, then check my email")
    assert s.queued == ["then check my email"]
    for _ in range(100):
        if len(agent.asked) == 2 and not s.busy.is_set():
            break
        time.sleep(0.02)
    assert agent.asked == ["open the browser", "then check my email"]


def test_stop_drops_the_queue():
    s, agent, rec = make(delay=0.2)
    s.hear("Hey Squawl, open the browser")
    time.sleep(0.05)
    s.hear("Hey Squawl, then check my email")
    s.stop()
    assert s.queued == []


# ---- Was that for me? --------------------------------------------------------------------------------
def quick(**kw):
    s, agent, rec = make(**kw)
    s.reply = lambda text: None  # skip the speech bubble pause
    return s, agent, rec


def never(heard, context):
    raise AssertionError(f"the model shouldn't be asked about {heard!r}")


def wait_for(condition):
    for _ in range(100):
        if condition():
            return True
        _sleep(0.02)
    return False


def test_the_sentence_after_hey_squawl_is_for_it():
    s, agent, rec = quick(judge=never)
    s.hear("Hey Squawl")
    s.hear("open my email")
    settle(s)
    assert agent.asked == ["open my email"]


def test_only_the_next_sentence_gets_a_free_pass():
    s, agent, rec = quick(judge=lambda heard, context: False)
    s.hear("Hey Squawl")
    s.hear("open my email")
    settle(s)
    s.hear("dinner at seven?")
    assert agent.asked == ["open my email"]


def test_the_window_counts_from_when_you_started_talking():
    s, agent, rec = quick(judge=lambda heard, context: True)
    now = time.monotonic()
    s.followup_until = now - 0.5
    s.hear("too late", started=now - 0.2)
    assert agent.asked == []
    s.hear("start a spreadsheet", started=now - 3)
    settle(s)
    assert agent.asked == ["start a spreadsheet"]


def test_plain_stop_works_mid_task_but_not_as_part_of_a_sentence():
    s, agent, rec = quick(judge=lambda heard, context: False)
    s.busy.set()
    s.hear("stop by the store later")
    time.sleep(0.05)
    assert not s.computer.stop_event.is_set()
    s.hear("Stop!")
    assert s.computer.stop_event.is_set()


def test_mid_task_talk_is_judged_with_the_task():
    seen = []
    s, agent, rec = quick(judge=lambda heard, context: seen.append(context) or "roof" in heard, delay=0.4)
    s.hear("Hey Squawl, draw a house")
    time.sleep(0.05)
    s.hear("what's for dinner")
    s.hear("make all the roofs red")
    assert wait_for(lambda: s.queued)
    assert s.queued == ["make all the roofs red"]
    assert s.trust_task is False  # "all" in a request isn't "yes to all"
    assert all("draw a house" in c for c in seen)


def test_mid_task_talk_is_ignored_without_a_judge():
    s, agent, rec = quick()
    s.busy.set()
    s.hear("what's for dinner")
    assert wait_for(lambda: rec.heard_log)
    assert s.queued == [] and rec.heard_log == [("what's for dinner", False)]


@pytest.mark.parametrize("answer,ran", [("yes", ["sort by date"]), ("no", [])])
def test_unsure_asks_and_yes_runs_it(answer, ran):
    s, agent, rec = quick(judge=lambda heard, context: None)
    s.followup_until = time.monotonic() + 5
    s.hear("sort by date")
    assert agent.asked == [] and rec.states[-1] == "asking"
    s.hear(answer)
    settle(s)
    assert agent.asked == ran


def test_verdict():
    from squawl.providers import verdict
    assert [verdict(a) for a in ("Yes.", "no", "Unsure", "", "maybe")] == [True, False, None, False, False]


def test_segment_notes_when_speech_started():
    frames = queue.Queue()
    for f in [np.zeros(FRAME, np.float32)] * 20 + [np.full(FRAME, 0.3, np.float32)] * 30 + [np.zeros(FRAME, np.float32)] * 40:
        frames.put(f)

    class L:
        paused, _closed, level, started, deaf_until = threading.Event(), threading.Event(), 0.0, 0.0, 0.0
    before = time.monotonic()
    next(segment(frames, L))
    # 67 frames were still waiting and 10 belong to the sentence: it began that long ago.
    assert L.started == pytest.approx(before - 77 * FRAME / RATE, abs=0.1)


# ---- Pace --------------------------------------------------------------------------------------------
def test_pace_by_voice():
    s, agent, rec = quick(judge=never)
    s.busy.set()
    s.hear("slow down a bit")
    assert s.computer.gap == PACES["calm"]
    s.hear("Squawl, speed up")
    s.hear("faster")
    assert s.computer.gap == PACES["fast"]


def test_speed_up_the_video_is_a_task():
    s, agent, rec = quick()
    s.hear("Hey Squawl, speed up the video")
    settle(s)
    assert agent.asked == ["speed up the video"] and s.computer.gap == PACES["normal"]


# ---- Half sentences ----------------------------------------------------------------------------------
@pytest.mark.parametrize("text,half", [
    ("open the", True), ("email the report to", True), ("make it red and...", True), ("rename the files,", True),
    ("turn it on", False), ("What is this for?", False), ("open my email.", False), ("log in", False),
])
def test_unfinished(text, half):
    assert phrases.unfinished(text) is half


def test_the_rest_is_joined_on():
    s, agent, rec = quick(judge=never)
    s.hear("Hey Squawl, email the report to...")
    assert agent.asked == []
    s.hear("Anna and say thanks")
    settle(s)
    assert agent.asked == ["email the report to Anna and say thanks"]


def test_a_sentence_squawl_talked_over_is_not_acted_on():
    s, agent, rec = quick(judge=never)
    s.hear("Hey Squawl, delete my old", cut=True)
    time.sleep(0.05)
    assert agent.asked == []
    s.hear("never mind")
    time.sleep(0.05)
    assert agent.asked == [] and s._held == ""


def test_squawl_asks_for_the_rest_then_gives_up(monkeypatch):
    monkeypatch.setattr("squawl.session.REST_SECONDS", 0.1)
    monkeypatch.setattr("squawl.session.FOLLOWUP_SECONDS", 0.3)
    s, agent, rec = quick(judge=never)
    notes = []
    s._note = notes.append
    s.hear("Hey Squawl, open the")
    assert wait_for(lambda: notes) and "rest" in notes[0] and "asking" in rec.states
    assert wait_for(lambda: s._held == "")
    assert agent.asked == []


def test_thats_all_runs_what_was_said(monkeypatch):
    s, agent, rec = quick(judge=never)
    s.hear("Hey Squawl, open my browser", cut=True)
    s.hear("that's it")
    settle(s)
    assert agent.asked == ["open my browser"]


def test_segment_keeps_what_you_said_when_squawl_talks_over_you():
    frames = queue.Queue()

    class L:
        paused, _closed, level, started, hearing, cut, deaf_until = threading.Event(), threading.Event(), 0.0, 0.0, False, False, 0.0
    for f in [np.zeros(FRAME, np.float32)] * 20 + [np.full(FRAME, 0.3, np.float32)] * 40:
        frames.put(f)
    found = []
    t = threading.Thread(target=lambda: found.extend(segment(frames, L)), daemon=True)
    t.start()
    assert wait_for(lambda: frames.empty()) and L.hearing
    L.paused.set()
    frames.put(np.zeros(FRAME, np.float32))
    assert wait_for(lambda: found) and L.cut
    L._closed.set()


# ---- Reading back --------------------------------------------------------------------------------------
def test_say_and_show_are_separate():
    both = "<say>You're about forty dollars under budget.</say>\n\n**Total:** $412.50\n- `Summary!C14` fixed"
    assert say.split(both) == ("You're about forty dollars under budget.", "**Total:** $412.50\n- `Summary!C14` fixed")
    assert say.split("<say>All done.</say>") == ("All done.", "All done.")
    assert say.split("<say>Cut off mid") == ("Cut off mid", "Cut off mid")


def test_without_a_say_part_the_opening_is_read():
    assert say.split("**Done!** See [the docs](http://x.y) \u2705\n```\ncode\n```")[0] == "Done! See the docs"
    spoken, shown = say.split("This is a sentence. " * 60)
    assert spoken.endswith("sentence.") and len(spoken) <= say.LIMIT and len(shown) > 1000


def test_your_own_pronunciations(tmp_path, monkeypatch):
    monkeypatch.setenv("XDG_CONFIG_HOME", str(tmp_path))
    (tmp_path / "squawl").mkdir()
    (tmp_path / "squawl" / "say.txt").write_text("# mine\nSQL = sequel\nNguyen = win\nbroken line\n")
    assert say.speakable("Ask Nguyen about SQL, not MySQL.") == "Ask win about sequel, not MySQL."


class FakeSpeaker:
    def __init__(self):
        self.said = []

    def speak(self, text):
        self.said.append(text)

    def stop(self):
        pass


def test_speaks_one_version_shows_the_other_and_repeats():
    s, agent, rec = make(judge=never)
    s.speaker, agent.reply = FakeSpeaker(), "<say>It's forty dollars.</say>\n$40.00"
    s.ask("how much")
    assert s.speaker.said == ["It's forty dollars."] and s.history[-1] == ("how much", "$40.00")
    s.take("say that again")
    assert wait_for(lambda: len(s.speaker.said) == 2) and s.speaker.said[1] == "It's forty dollars."
    assert agent.asked == ["how much"]


def test_the_model_is_only_asked_for_speech_when_someone_listens():
    from squawl.providers.common import system_prompt
    assert "<say>" in system_prompt(spoken=True) and "<say>" not in system_prompt()


# ---- Microphone off until you press the key --------------------------------------------------------------
class FakeMic:
    """Stands in for sounddevice. Speaks one sentence each time it's opened, or stays silent."""

    def __init__(self, speaks):
        self.on, self.opened, self.speaks = False, 0, speaks

    def InputStream(self, callback, **_):  # noqa: N802
        mic = self

        class Stream:
            def __enter__(self):
                mic.on, mic.opened = True, mic.opened + 1
                for level, n in ((0, 20), (0.3 if mic.speaks else 0, 30), (0, 40)):
                    for _ in range(n):
                        callback(np.full((FRAME, 1), level, np.float32), None, None, None)

            def __exit__(self, *_):
                mic.on = False
        return Stream()


def key_listener(monkeypatch, speaks=True):
    import sys

    from squawl.voice import listen as L
    mic = FakeMic(speaks)
    monkeypatch.setitem(sys.modules, "sounddevice", mic)
    monkeypatch.setattr(L, "QUIET_SECONDS", 0.2)
    listener = L.Listener.__new__(L.Listener)
    listener.mic, listener.level, listener.hearing, listener.cut, listener.started = None, 0.0, False, False, 0.0
    listener.by_key, listener._give_up = True, float("inf")
    listener.paused, listener._open, listener._forced, listener._closed = (threading.Event() for _ in range(4))
    listener.transcribe = lambda audio: "open my email"
    return listener, mic


def test_the_microphone_stays_off_until_the_key(monkeypatch):
    listener, mic = key_listener(monkeypatch)
    heard = []

    def run():
        for text in listener.utterances():
            heard.append((text, mic.on, listener.take_forced()))

    threading.Thread(target=run, daemon=True).start()
    _sleep(0.4)
    assert mic.opened == 0 and heard == []
    for n in (1, 2):
        listener.push_to_talk()
        assert wait_for(lambda n=n: len(heard) == n)
        assert heard[-1] == ("open my email", False, True)  # off again before Squawl acts, and no name needed
        assert mic.opened == n
    _sleep(0.3)
    assert mic.opened == 2 and not mic.on
    listener.close()


def test_the_microphone_closes_again_if_nobody_speaks(monkeypatch):
    listener, mic = key_listener(monkeypatch, speaks=False)
    threading.Thread(target=lambda: list(listener.utterances()), daemon=True).start()
    listener.push_to_talk()
    assert wait_for(lambda: mic.opened == 1)
    assert wait_for(lambda: not mic.on)
    listener.close()


def test_squawl_opens_the_microphone_when_it_expects_an_answer(monkeypatch):
    monkeypatch.setattr("squawl.session.ANSWER_SECONDS", 0.05)
    s, agent, rec = quick(judge=never)
    s.confirm("key", {"text": "Return"})
    assert s.listener.opened == 1
    s.hear("Hey Squawl")
    assert s.listener.opened == 2


def test_a_locked_screen_does_not_cost_a_call():
    s, agent, rec = make()
    s.computer.backend.locked = lambda: True
    assert "locked" in s.ask("open my browser")
    assert agent.asked == []
