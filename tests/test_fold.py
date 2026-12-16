"""Folded pictures: smaller, with nothing missing, and every click still lands where it was meant."""

import io
import base64

import pytest
from PIL import Image, ImageDraw

from squawl.computer import INEXACT, Computer
from squawl.fold import FIELD, Fold, Folded
from test_computer import FakeBackend

W, H = 1400, 900
BUTTONS = [(40, 12, 110, 40), (1250, 12, 1370, 40), (420, 300, 560, 340), (420, 700, 560, 740), (900, 705, 1010, 735)]


def page(canvas=False):
    img = Image.new("RGB", (W, H), "white")
    d = ImageDraw.Draw(img)
    d.rectangle((0, 0, W, 50), fill="#eeeeee")
    for i, box in enumerate(BUTTONS):
        d.rectangle(box, fill="#2E9BFF")
        d.text((box[0] + 8, box[1] + 8), f"Button {i}", fill="black")
    if canvas:
        d.rectangle((420, 380, 1010, 660), outline="black")
    return img


class Screen(FakeBackend):
    def __init__(self, img):
        super().__init__(*img.size)
        self.img = img

    def screenshot(self):
        return self.img.copy()

    def glance(self, size=(98, 63)):
        return bytes(max(1, p) for p in self.img.convert("L").resize(size, Image.BOX).tobytes())


def looking_at(img):
    """A Computer whose model has just seen the folded picture."""
    c = Computer(Screen(img), fold=True)
    c.gap = 0
    sent = c.run("screenshot", {}).content[0]["source"]["data"]
    c.shown()
    return c, Image.open(io.BytesIO(base64.b64decode(sent)))


def test_much_smaller_and_every_click_lands():
    c, sent = looking_at(page())
    assert sent.width * sent.height < W * H / 3
    for x0, y0, x1, y1 in BUTTONS:
        for spot in ((x0 + 2, y0 + 2), ((x0 + x1) / 2, (y0 + y1) / 2), (x1 - 2, y1 - 2)):
            at = c._view.to_picture(*spot)
            c.run("left_click", {"coordinate": list(at)})
            assert x0 <= c.backend.pos[0] <= x1 and y0 <= c.backend.pos[1] <= y1
            assert abs(c.backend.pos[0] - spot[0]) <= 8 and abs(c.backend.pos[1] - spot[1]) <= 8


def test_nothing_is_resized_or_lost():
    img = page()
    v = Folded(img)
    for x0, y0, _, _ in BUTTONS:  # their words
        a, b = v.to_picture(x0, y0)
        assert v.image.crop((a, b, a + 60, b + 26)).tobytes() == img.crop((x0, y0, x0 + 60, y0 + 26)).tobytes()


def test_the_middle_of_a_gap_is_the_middle_of_the_gap():
    v = Folded(page())
    (_, above), (_, below) = v.to_picture(420, 341), v.to_picture(420, 699)
    assert abs(v.to_screen(v.to_picture(420, 320)[0], (above + below) / 2)[1] - 520) < 40


def test_an_empty_box_keeps_its_size():
    v = Folded(page(canvas=True))
    (a, b), (e, f) = v.to_picture(420, 380), v.to_picture(1010, 660)
    assert (e - a, f - b) == (590, 280)
    assert v.exact([[a + 100, b + 100], [a + 200, b + 200]])


@pytest.mark.parametrize("img", [Image.new("RGB", (W, H), "black"), Image.effect_noise((W, H), 90).convert("RGB")])
def test_empty_and_full_screens(img):
    v = Folded(img)
    assert v.image.size == ((168, 168) if img.getpixel((0, 0)) == (0, 0, 0) else (W, H))
    assert v.to_screen(0, 0)[0] <= v.to_screen(v.image.width + 50, 0)[0] < W


def test_drawing_needs_real_distances_so_the_next_picture_is_whole():
    c, _ = looking_at(page())
    empty = c._view.to_picture(700, 520)
    refused = c.run("left_mouse_down", {})
    assert refused.is_error and refused.content == [{"type": "text", "text": INEXACT}] and not c.backend.calls
    assert c.run("click_points", {"points": [list(empty), [empty[0] + 9, empty[1] + 9]]}).is_error
    c.run("screenshot", {})
    c.shown()
    assert c._view is None
    c.run("left_mouse_down", {})
    assert c.backend.calls[-1] == ("down", "left")
    c.new_task()
    c.run("screenshot", {})
    c.shown()
    assert c._view


def desk():
    """Two windows over a wallpaper that's busy everywhere. The one in front is at 100,200."""
    img = Image.effect_noise((W, H), 90).convert("RGB")
    img.paste(page().crop((0, 0, 700, 500)), (650, 350))
    img.paste(page().crop((0, 0, 400, 300)), (100, 200))
    return img


def test_after_the_first_look_only_the_front_window_and_changes_count():
    c = Computer(Screen(desk()), fold=True)
    c.gap = 0
    c.backend.front = lambda: [(100, 200, 500, 500)]
    c.backend.img = quiet = desk()
    size = lambda: (c.run("screenshot", {}), c._next_view.image.size)[1]  # noqa: E731
    assert size() == (W, H)  # everything, and there's no emptiness to fold
    c.run("key", {"text": "a"})
    front = size()
    assert front[0] * front[1] < W * H / 6
    assert size() == (W, H)  # twice in a row
    c.run("key", {"text": "a"})
    c.backend.img = quiet.copy()
    c.backend.img.paste(page().crop((0, 0, 200, 120)), (1150, 60))
    with_popup = size()
    assert with_popup[0] > front[0] and c._next_view.to_screen(*c._next_view.to_picture(1200, 80)) == (1200, 80)
    c.new_task()
    assert size() == (W, H)


def test_a_front_window_that_is_gone_means_everything():
    c = Computer(Screen(page()), fold=True)
    c.gap = 0
    c.backend.front = lambda: 1 / 0
    c.run("screenshot", {})
    c.run("key", {"text": "a"})
    c.run("screenshot", {})
    assert c._next_view.image.size == Folded(page()).image.size


def test_the_model_hears_how_the_pictures_work():
    c = Computer(Screen(page()), fold=True)
    c.backend.system = "TestOS"
    assert c.about == f"TestOS. {Fold.note}" and Computer(Screen(page())).about == ""


def test_dragging_from_thing_to_thing_is_fine():
    c, _ = looking_at(page())
    a, b = (c._view.to_picture(*spot) for spot in ((430, 310), (910, 715)))
    assert not c.run("left_click_drag", {"start_coordinate": list(a), "coordinate": list(b)}).is_error
    assert [call[1:] for call in c.backend.calls if call[0] == "move"] == [(430, 310), (910, 715)]


def test_steps_sent_together_use_the_picture_they_were_planned_from():
    c, _ = looking_at(page())
    at = list(c._view.to_picture(440, 715))
    c.backend.img = page(canvas=True)  # another layout
    c.run("screenshot", {})
    c.run("left_click", {"coordinate": at})
    assert c.backend.pos == (440, 715)


def test_positions_squawl_tells_the_model_are_in_its_picture():
    c, _ = looking_at(page())
    c.backend.pos = (490, 720)
    assert c.run("cursor_position", {}).content[0]["text"] == "X={}, Y={}".format(*c._view.to_picture(490, 720))


def test_a_zoom_shows_the_real_screen():
    c, _ = looking_at(page())
    a, b = c._view.to_picture(420, 300), c._view.to_picture(560, 740)
    shown = Image.open(io.BytesIO(base64.b64decode(c.run("zoom", {"region": [*a, *b]}).content[0]["source"]["data"])))
    assert abs(shown.height / shown.width - 440 / 140) < 0.1


def test_a_look_waits_for_the_click_to_show():
    import threading

    c = Computer(Screen(page()))
    c.gap = 0
    c.run("left_click", {"coordinate": [490, 720]})
    after = page(canvas=True)
    threading.Timer(0.1, lambda: setattr(c.backend, "img", after)).start()
    sent = Image.open(io.BytesIO(base64.b64decode(c.run("zoom", {"region": [400, 360, 1030, 680]}).content[0]["source"]["data"])))
    assert sent.convert("L").getextrema()[0] < 60  # the box is there


def test_a_task_that_points_at_something_gets_a_folded_picture_too():
    c = Computer(Screen(page()), fold=True)
    c.backend.pos = (490, 720)
    at = c.pointer()
    c.new_task()
    c.backend.img = Image.new("RGB", (W, H), "black")  # the picture was already taken
    c.run("screenshot", {})
    assert c._next_view.image.size == Folded(page()).image.size and at == c._next_view.to_picture(490, 720)
    c.run("screenshot", {})
    assert c._next_view.image.size == (168, 168)


def test_a_position_from_an_earlier_picture_is_refused():
    c, _ = looking_at(page())
    old = c._view.to_picture(440, 715)
    c.backend.img = page(canvas=True)
    c.run("screenshot", {})
    c.shown()
    while c._view.on_something(*old, reach=FIELD):  # make sure it means an empty spot in this one
        old = (old[0] + 5, old[1] + 5)
    assert not c.run("left_click", {"coordinate": list(old)}).is_error  # right after the picture it's on purpose, like closing a menu
    refused = c.run("left_click", {"coordinate": list(old)})
    assert refused.is_error and "own positions" in refused.content[0]["text"]
    assert not c.run("left_click", {"coordinate": list(c._view.to_picture(440, 715))}).is_error


def test_drawing_on_an_empty_canvas_is_fine():
    c, _ = looking_at(page(canvas=True))
    x, y = c._view.to_picture(600, 500)
    c.run("mouse_move", {"coordinate": [x, y]})
    assert not c.run("left_mouse_down", {}).is_error
    c.run("mouse_move", {"coordinate": [x + 100, y + 60]})
    assert c.backend.pos == (700, 560)
    c.run("left_mouse_up", {})
    c.run("screenshot", {})
    assert c._next_view is None  # from here on, distances matter
