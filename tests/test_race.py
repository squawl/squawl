"""The race's referee: every task starts unsolved, a proper solution passes, and near misses don't."""

import json
import math
import shutil
import sys
import threading
import urllib.request
from functools import partial
from http.server import ThreadingHTTPServer
from pathlib import Path

import pytest
from PIL import Image

sys.path.insert(0, str(Path(__file__).parents[1] / "race"))
import compare  # noqa: E402
import run as race  # noqa: E402
from tasks import CLAIM, GUESTS, LETTER, LONGER, PHOTOS, SCANS, SORTED, TASKS, UPDATED, text_of  # noqa: E402

TASK = {t.name: t for t in TASKS + LONGER}


def ring(cx=400, cy=250, r=100, n=60):
    return [[cx + r * math.cos(i * math.tau / n), cy + r * math.sin(i * math.tau / n)] for i in range(n)]


def rename(d, style="beach-{}.png"):
    for i, n in enumerate(PHOTOS, 1):
        (d / "Photos" / n).rename(d / "Photos" / style.format(i))


def sort(d, skip=""):
    for kind, files in SORTED.items():
        (d / kind).mkdir()
        for f in files - {skip}:
            (d / f).rename(d / kind / f)


def copy_invoice(d, number):
    (d / "Found").mkdir()
    for f in (d / "Invoices").iterdir():
        if f"number: {number}" in f.read_text():
            shutil.copy(f, d / "Found")


def turn(d, degrees):
    with Image.open(d / "picture.png") as img:
        img.rotate(degrees, expand=True).save(d / "picture.png")


def scans(d, swap=False):
    (d / "Scans" / "2025").mkdir()
    for i, (_, shop, iso) in enumerate(SCANS, 1):
        if swap and i in (1, 6):
            shop = {1: "Lumen Electric", 6: "Harbor Cafe"}[i]
        (d / "Scans" / f"scan-{i}.png").rename(d / "Scans" / ("2025" if iso < "2026" else "") / f"{iso} {shop}.png")


SENT = {k: f"${v:.2f}" for k, v in CLAIM.items()}
BOOKED = {"day": "Thursday", "time": "14:00", "title": "Budget review"}
FORM = {"name": "Maya Lindqvist", "email": "maya@example.com", "city": "Bergen", "day": "Saturday", "lunch": "yes"}
RTF = (r"{\rtf1\ansi{\fonttbl\f0\fswiss Helvetica;}{\colortbl;\red255\green255\blue255;}\f0\fs24 \cf0 Salt on quiet wind"
       "\\\nwaves fold over waves again\\\nthe moon pulls them home}")
GOOD = {
    "rename": lambda d, web: rename(d), "sort": lambda d, web: sort(d), "invoice": lambda d, web: copy_invoice(d, 4471),
    "haiku": lambda d, web: (d / "Haiku.rtf").write_text(RTF), "letter": lambda d, web: (d / "letter.txt").write_text(LETTER),
    "form": lambda d, web: web.update(form=FORM), "cheapest": lambda d, web: web.update(cart=["south"]),
    "prices": lambda d, web: (d / "prices.txt").write_text("12.40\n7.25\n18.95\n3.15\n9.80\n51.55\n"), "question": lambda d, web: web.update(answer=["1987"]),
    "rotate": lambda d, web: turn(d, -90), "circle": lambda d, web: web.update(drawing=ring()),
    "expenses": lambda d, web: web.update(claim=[SENT]), "meeting": lambda d, web: web.update(booking=[BOOKED]),
    "guests": lambda d, web: (d / "guests.txt").write_text("\n".join(UPDATED)), "scans": lambda d, web: scans(d),
}
BAD = [
    ("rename", lambda d, web: rename(d, "beach{}.png")), ("sort", lambda d, web: sort(d, skip="todo.txt")), ("invoice", lambda d, web: copy_invoice(d, 4417)),
    ("haiku", lambda d, web: (d / "haiku.txt").write_text("only one line here")), ("letter", lambda d, web: (d / "letter.txt").write_text(LETTER + "P.S. Hello!")),
    ("form", lambda d, web: web.update(form={**FORM, "day": "Sunday"})), ("cheapest", lambda d, web: web.update(cart=["north"])),
    ("cheapest", lambda d, web: web.update(cart=["north", "south"])), ("prices", lambda d, web: (d / "prices.txt").write_text("12.40\n7.25\n18.95\n3.15\n9.80\n51.45\n")),
    ("question", lambda d, web: web.update(answer=["1979", "1987"])), ("rotate", lambda d, web: turn(d, 90)), ("rotate", lambda d, web: turn(d, 180)),
    ("circle", lambda d, web: web.update(drawing=ring(cx=120, cy=90, r=60))), ("circle", lambda d, web: web.update(drawing=[[300 + i * 4, 250] for i in range(50)])),
    ("circle", lambda d, web: web.update(drawing=[[x, y] for x in range(300, 501, 10) for y in (150, 350)] + [[x, y] for y in range(150, 351, 10) for x in (300, 500)])),  # a square
    ("expenses", lambda d, web: web.update(claim=[{**SENT, "travel": "145.25", "total": "480.40"}])), ("expenses", lambda d, web: web.update(claim=[SENT, SENT])),
    ("expenses", lambda d, web: web.update(claim=[{**SENT, "meals": "about 50"}])), ("meeting", lambda d, web: web.update(booking=[{**BOOKED, "time": "10:00"}, BOOKED])),
    ("guests", lambda d, web: (d / "guests.txt").write_text("\n".join([*GUESTS[:-1], "Tom Bakker, no, fish"]))), ("scans", lambda d, web: scans(d, swap=True)),
]


@pytest.fixture
def start(tmp_path):
    def go(name):
        race.fresh(tmp_path / "Race")
        TASK[name].setup(tmp_path / "Race")
        return tmp_path / "Race", {}
    return go


def test_every_task_is_covered():
    assert len(TASKS) == 12 and len(LONGER) == 4 and set(TASK) - {"dark"} == set(GOOD)


@pytest.mark.parametrize("name", GOOD)
def test_starts_unsolved_and_a_good_solution_passes(start, name):
    d, web = start(name)
    assert not TASK[name].right(d, web)
    GOOD[name](d, web)
    assert TASK[name].right(d, web)


@pytest.mark.parametrize("name,do", BAD, ids=[n for n, _ in BAD])
def test_near_misses_do_not_count(start, name, do):
    d, web = start(name)
    do(d, web)
    assert not TASK[name].right(d, web)


def test_rich_text_is_read_as_text(tmp_path):
    (tmp_path / "a.rtf").write_text(RTF)
    assert text_of(tmp_path / "a.rtf").splitlines() == ["Salt on quiet wind", "waves fold over waves again", "the moon pulls them home"]


def test_never_deletes_a_folder_that_is_not_its_own(tmp_path):
    mine = tmp_path / "Race"
    mine.mkdir()
    (mine / "thesis.txt").write_text("years of work")
    with pytest.raises(SystemExit):
        race.fresh(mine)
    assert (mine / "thesis.txt").exists()


def test_pages_report_what_was_done():
    server = ThreadingHTTPServer(("127.0.0.1", 0), partial(race.Pages, directory=str(Path(race.__file__).parent / "site")))
    threading.Thread(target=server.serve_forever, daemon=True).start()
    race.Pages.web.clear()
    post = lambda what, value: urllib.request.urlopen(urllib.request.Request(f"http://127.0.0.1:{server.server_port}/did/{what}", json.dumps(value).encode()))  # noqa: E731
    try:
        post("answer+", "1979")
        post("answer+", "1987")
        post("form", FORM)
        assert race.Pages.web == {"answer": ["1979", "1987"], "form": FORM}
        for t in TASKS + LONGER:
            if t.opens:
                assert urllib.request.urlopen(f"http://127.0.0.1:{server.server_port}/{t.opens}").status == 200
    finally:
        server.shutdown()
        race.Pages.web.clear()


def test_handing_over_starts_the_clock_after_sending(tmp_path, monkeypatch):
    """A pretend agent that gets the job done two seconds in, and one that undoes it again."""
    monkeypatch.setattr(race, "opened", lambda task, folder: None)
    monkeypatch.setattr(race.sys.stdin, "isatty", lambda: False, raising=False)

    class Hands:
        SETTLE = 8
        sent, stopped = [], 0
        pressed: list = []

        def __init__(self, undo):
            self.undo = undo

        def send(self, text):
            self.sent.append(text)
            threading.Timer(0.8, lambda: race.Pages.web.update(answer=["1987"])).start()
            if self.undo:
                threading.Timer(1.6, lambda: race.Pages.web.update(answer=["1987", "1979"])).start()

        def busy(self):
            return self.undo

        def cheer(self, seconds):
            self.cheered = seconds

        def key(self):
            return "h" if not self.pressed and not self.pressed.append("h") else ""

        def stop(self):
            type(self).stopped += 1

    good = race.attempt(TASK["question"], "skydive", tmp_path / "Race", 20, [], tmp_path / "log", Hands(undo=False))
    assert good["finished"] < 7  # moved on once it was quiet, instead of waiting it out
    assert good["helped"] == 1 and good["solved"] and 0.5 <= good["seconds"] <= 2 and Hands.sent == [TASK["question"].say] and Hands.stopped == 1
    undone = race.attempt(TASK["question"], "skydive", tmp_path / "Race", 6, [], tmp_path / "log", Hands(undo=True))
    assert not undone["solved"] and undone["seconds"] is None


def test_only_closes_what_was_not_there_before(monkeypatch):
    said, terminals = [], ["11, 12"]

    def script(text):
        said.append(text)
        return terminals[0] if text.endswith("get id of every window") else "true" if text.endswith("is running") else ""

    monkeypatch.setattr(race, "MAC", True)
    monkeypatch.setattr(race, "script", script)
    windows = race.Windows()
    terminals[0] = "11, 12, 47"
    said.clear()
    windows.tidy()
    closed = [t for t in said if "close window id" in t]
    assert len(closed) == 1 and "close window id 47" in closed[0] and "not (busy" in closed[0]
    assert not any("System Settings" in t for t in said)  # it was open before, so it's yours
    assert all(race.SITE in t for t in said if "Chrome" in t or "Safari" in t)  # only our own pages


def test_the_three_calendars_leave_one_hour_free():
    import re
    page = (Path(race.__file__).parent / "site" / "meeting.html").read_text()
    weeks = [[row.split("|") for row in re.findall(r'"([^"]*)"', week)] for week in re.findall(r"(?:ana|ben|chloe): \[(.*?)\],\n", page)]
    free = lambda people: [(hour, day) for hour in range(8) for day in range(5) if not any(w[hour][day] for w in people)]  # noqa: E731
    assert len(weeks) == 3 and free(weeks) == [(5, 3)]  # Thursday, 14:00
    assert all(len(free([w for w in weeks if w is not one])) > 1 for one in weeks)  # all three calendars matter


def test_compares_agents_and_keeps_misses(tmp_path, capsys):
    def results(name, who, *tries):
        (tmp_path / name).write_text(json.dumps({"who": who, "tries": [{"task": t, "solved": s is not None, "seconds": s} for t, s in tries]}))
        return tmp_path / name

    files = [results("a", "one", ("x", 3.0), ("x", None), ("y", 5.0)), results("b", "one", ("x", 9.0)), results("c", "two", ("x", 4.0), ("y", None))]
    assert compare.tries(files) == {"one": {"x": [3.0, None, 9.0], "y": [5.0]}, "two": {"x": [4.0], "y": [None]}}
    assert compare.middle([3.0, None, 9.0]) == 6.0 and compare.middle([None]) is None
    compare.main(files)
    said = capsys.readouterr().out
    assert "one: solved 3 of 4, middle times add up to 6.0 s" in said  # only tasks both have solved
    assert "two: solved 1 of 2, middle times add up to 4.0 s" in said and "3.0, miss, 9.0" in said
