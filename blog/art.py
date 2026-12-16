"""A drawing for every post: soft blobs in Squawl's colors, with one eye somewhere.

The post's name decides everything, so each post looks different but never changes.
Try some:  python blog/art.py any words here > /tmp/art.svg
"""

from __future__ import annotations

import math
import random
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).parents[1] / "art"))
from character import text  # noqa: E402  Sniglet as outlines, so no font is needed
from glyphs import GLYPHS  # noqa: E402

W, H = 1200, 630
BLUE, BLACK, SILVER = "#2E9BFF", "#0B0C10", "#E3E7EE"
SKY, PALE, WHITE = "#8CC8FF", "#C9E4FF", "#F6F7F9"  # blue, lighter and lighter
# Background, then the colors that look good on it, largest shapes first.
MOODS = [
    (SILVER, [PALE, BLUE, WHITE, BLACK, SKY]), (PALE, [SKY, WHITE, BLUE, SILVER, BLACK]), (BLUE, [SKY, BLACK, PALE, WHITE, SILVER]),
    (BLACK, [BLUE, "#232730", SKY, SILVER, PALE]), (WHITE, [SILVER, SKY, BLUE, PALE, BLACK]), (SKY, [BLUE, PALE, WHITE, BLACK, SILVER]),
]


def blob(r: random.Random, x: float, y: float, w: float, h: float, color: str, wobble: float = .16, turn: float = 0) -> str:
    """A smooth closed shape through a few points around an ellipse."""
    n = r.randint(6, 8)
    points = []
    for i in range(n):
        a = math.tau * i / n + turn
        k = 1 + r.uniform(-wobble, wobble)
        points.append((x + math.cos(a) * w / 2 * k, y + math.sin(a) * h / 2 * k))
    d = f"M{points[0][0]:.0f} {points[0][1]:.0f}"
    for i in range(n):  # Catmull-Rom through the points, written as Bezier curves
        p0, p1, p2, p3 = (points[(i + j) % n] for j in (-1, 0, 1, 2))
        c1 = (p1[0] + (p2[0] - p0[0]) / 5.4, p1[1] + (p2[1] - p0[1]) / 5.4)
        c2 = (p2[0] - (p3[0] - p1[0]) / 5.4, p2[1] - (p3[1] - p1[1]) / 5.4)
        d += f"C{c1[0]:.0f} {c1[1]:.0f} {c2[0]:.0f} {c2[1]:.0f} {p2[0]:.0f} {p2[1]:.0f}"
    return f'<path d="{d}Z" fill="{color}"/>'


def eye(r: random.Random, x: float, y: float, size: float, on: str) -> str:
    """Squawl's eye, looking somewhere. Only ever one per drawing."""
    ink, shine = (SILVER, BLACK) if on in (BLACK, "#232730") else (BLACK, WHITE)
    dx, dy = r.uniform(-.12, .12) * size, r.uniform(-.08, .08) * size
    return (f'<ellipse cx="{x + dx:.0f}" cy="{y + dy:.0f}" rx="{size * .33:.0f}" ry="{size * .46:.0f}" fill="{ink}"/>'
            f'<circle cx="{x + dx - size * .1:.0f}" cy="{y + dy - size * .18:.0f}" r="{size * .135:.0f}" fill="{shine}"/>'
            f'<circle cx="{x + dx + size * .08:.0f}" cy="{y + dy + size * .13:.0f}" r="{size * .055:.0f}" fill="{shine}"/>')


def squiggle(r: random.Random, x: float, y: float, color: str) -> str:
    step, up, n = r.randint(34, 52), r.randint(26, 44), r.randint(2, 4)
    d = f"M{x:.0f} {y:.0f}" + "".join(f"q{step / 2:.0f} {-up if i % 2 else up} {step} 0" for i in range(n))
    return f'<path d="{d}" fill="none" stroke="{color}" stroke-width="{r.randint(11, 16)}" stroke-linecap="round" transform="rotate({r.randint(-40, 40)} {x:.0f} {y:.0f})"/>'


# Scenes return (shapes, where the eye goes, its size, the color it sits on).
def hills(r, c):
    shapes, x = [], -60.0
    for i, color in enumerate((c[0], c[2], c[1])):
        for _ in range(3):
            shapes.append(blob(r, x % 1300, 560 + i * 60, r.randint(480, 700), r.randint(420, 600) - i * 90, color, .1))
            x += r.randint(380, 520)
    sx = r.randint(250, 950)
    size = r.randint(210, 270)
    return [blob(r, sx, 190, size, size, c[3], .07), *shapes], (sx, 190), size * .42, c[3]


def friends(r, c):
    big_x, big = r.choice([400, 800]), r.randint(430, 520)
    other = W - big_x
    return ([blob(r, other + r.randint(-60, 60), 330, 560, 520, c[0], .2), blob(r, other, 400, 270, 250, c[3], .12),
             blob(r, big_x, 340, big * 1.08, big, c[1], .09), blob(r, (big_x + other) / 2, 560, 250, 180, c[2], .12)],
            (big_x, 320), big * .42, c[1])


def drift(r, c):
    spots = [(x, y) for x in (190, 470, 750, 1030) for y in (170, 450)]
    r.shuffle(spots)
    shapes = [blob(r, x + r.randint(-60, 60), y + r.randint(-50, 50), r.randint(170, 330), r.randint(150, 290), c[i % 5], .18) for i, (x, y) in enumerate(spots[1:7])]
    x, y = spots[0][0], 315
    return shapes + [blob(r, x, y, 340, 320, c[1], .1)], (x, y - 10), 140, c[1]


def pebbles(r, c):
    x, y, shapes = r.choice([360, 600, 840]), 570, [blob(r, r.choice([200, 1000]), 320, 620, 640, c[0], .2)]
    w = 480
    for i in range(4):
        h = w * .42
        x += r.randint(-34, 34)
        color = c[(i + 1) % 4 + (i == 3)]
        shapes.append(blob(r, x, y - h / 2, w, h, color, .05))
        last = (x, y - h / 2, h, color)
        y -= h * .94
        w *= .78
    return shapes, last[:2], last[2] * .72, last[3]


def peek(r, c):
    side = r.choice([0, W])
    x = 330 if side == 0 else W - 330
    return ([blob(r, W - side, 80, 760, 560, c[0], .16), blob(r, W - side - (90 if side == 0 else -90), 560, 520, 420, c[2], .16),
             blob(r, side + (120 if side == 0 else -120), 430, 900, 800, c[1], .08)], (x, 300), 240, c[1])


def _start(name: str):
    r = random.Random(f"squawl {name}")
    return r, r.choice(MOODS), r.choice([hills, friends, drift, pebbles, peek])


def look(name: str) -> tuple[str, str]:
    """Background and scene. Two drawings that share both look alike, whatever else differs."""
    _, (background, _), scene = _start(name)
    return background, scene.__name__


def _paint(name: str) -> tuple[str, float]:
    """The shapes, and how far across the eye is."""
    r, (background, colors), scene = _start(name)
    shapes, (x, y), size, on = scene(r, colors)
    bits = []
    while len(bits) < 6:  # confetti, kept clear of the eye
        bx, by = r.randint(60, W - 60), r.randint(50, H - 50)
        if math.hypot(bx - x, by - y) < size * 1.5 + 70:
            continue
        color = r.choice([c for c in colors if c != background])
        s = r.randint(22, 52)
        bits.append(squiggle(r, bx, by, color) if len(bits) < 2 else blob(r, bx, by, s, s, color, .12))
    return f'<rect width="{W}" height="{H}" fill="{background}"/>' + "".join(shapes + bits) + eye(r, x, y, size, on), x


def drawing(name: str) -> str:
    return f'<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 {W} {H}">{_paint(name)[0]}</svg>\n'


def share_card(name: str, title: str, byline: str) -> str:
    """What people see when the post is shared: its title next to its drawing."""
    art, eye_x = _paint(name)
    if missing := sorted(set(title) - set(GLYPHS)):
        raise SystemExit(f"{title!r}: the logo font has no {' '.join(missing)}. Reword the title, or add it in art/make_glyphs.py.")
    words, size = title.split(), 46.0
    while True:  # the largest size that fits the space
        lines = [""]
        for word in words:
            line = f"{lines[-1]} {word}".strip()
            if text(line, size, BLACK)[1] > 560 and lines[-1]:
                lines.append(word)
            else:
                lines[-1] = line
        if size < 24 or (len(lines) * size * 2.15 <= 380 and all(text(line, size, BLACK)[1] <= 560 for line in lines)):
            break
        size -= 1
    top = 300 - (len(lines) - 1) * size * 2.15 / 2
    title_svg = "".join(text(line, size, BLACK, 64, top + i * size * 2.15)[0] for i, line in enumerate(lines))
    left = max(0, min(W - 520, eye_x - 260))
    return (f'<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 {W} {H}"><rect width="{W}" height="{H}" fill="{WHITE}"/>'
            f'<svg x="{W - 520}" y="0" width="520" height="{H}" viewBox="{left:.0f} 0 520 {H}">{art}</svg>'
            f'{title_svg}{text(byline, 15, "#5B6270", 64, 566)[0]}</svg>\n')


if __name__ == "__main__":
    print(drawing(" ".join(sys.argv[1:]) or "squawl"))
