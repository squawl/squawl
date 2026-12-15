"""The illustrated panels on the homepage, as web/scenes/*.svg.

Same soft shapes and colors as the blog's drawings (blog/art.py), but composed by hand. Squawl is
always blue with one eye, and nothing else has eyes. Movement is slow, and stops for people who
ask their system for less of it.

    python art/scenes.py
"""

from __future__ import annotations

import random
import sys
from pathlib import Path

ROOT = Path(__file__).parents[1]
sys.path.insert(0, str(ROOT / "blog"))
from art import BLACK, BLUE, PALE, SILVER, SKY, WHITE, blob  # noqa: E402

INK = "#232730"  # a step up from black, for shapes on black
STYLE = """<style>
.a,.b,.c{transform-box:fill-box;transform-origin:center;animation:drift 7s ease-in-out infinite alternate}
.b{animation-duration:9s;animation-delay:-4s}.c{animation-duration:11s;animation-delay:-7s}
@keyframes drift{from{transform:translateY(-5px) rotate(-1.5deg)}to{transform:translateY(6px) rotate(1.5deg)}}
.bar{transform-box:fill-box;transform-origin:center;animation:say 1.1s ease-in-out infinite alternate}
@keyframes say{from{transform:scaleY(.35)}to{transform:scaleY(1)}}
.lid{transform-box:fill-box;transform-origin:center;animation:blink 6s infinite}
@keyframes blink{0%,95%,100%{transform:scaleY(1)}97.5%{transform:scaleY(.06)}}
@media (prefers-reduced-motion:reduce){*{animation:none!important}}
</style>"""


def squawl(x: float, y: float, size: float, look=(0.0, 0.0), asleep=False, tilt=0) -> str:
    """The mascot, standing at (x, y). look goes from -1 to 1 each way."""
    k = size / 188
    dx, dy = look[0] * 22, look[1] * 18
    eye = ('<path d="M86 126Q120 150 154 126" fill="none" stroke="#0B0C10" stroke-width="13" stroke-linecap="round"/>' if asleep else
           f'<g class="lid" transform-origin="{120 + dx} {118 + dy}"><ellipse cx="{120 + dx}" cy="{118 + dy}" rx="32.5" ry="45.5" fill="{BLACK}"/>'
           f'<circle cx="{109.6 + dx}" cy="{99.8 + dy}" r="13.7" fill="{SILVER}"/><circle cx="{128 + dx}" cy="{131 + dy}" r="5.5" fill="{SILVER}"/></g>')
    return (f'<g transform="translate({x - 120 * k:.1f} {y - 212 * k:.1f}) scale({k:.3f}) rotate({tilt} 120 212)">'
            f'<path d="M120 34C180 34 214 76 214 130C214 184 178 212 120 212C62 212 26 184 26 130C26 76 60 34 120 34Z" fill="{BLUE}"/>{eye}</g>')


def bars(x: float, y: float, heights: list[int], color: str) -> str:
    return "".join(f'<rect class="bar" style="animation-delay:-{i * .37:.2f}s" x="{x + i * 17}" y="{y - h / 2}" width="9" height="{h}" rx="4.5" fill="{color}"/>'
                   for i, h in enumerate(heights))


def lines(x: float, y: float, widths: list[int], color: str, gap=20) -> str:
    return "".join(f'<rect x="{x}" y="{y + i * gap}" width="{w}" height="9" rx="4.5" fill="{color}"/>' for i, w in enumerate(widths))


def window(x, y, w, h, tilt, fill, bar, inside, cls) -> str:
    dots = "".join(f'<circle cx="{18 + i * 15}" cy="14" r="4.5" fill="{fill}"/>' for i in range(3))
    return (f'<g transform="translate({x} {y}) rotate({tilt})"><g class="{cls}"><rect width="{w}" height="{h}" rx="20" fill="{fill}"/>'
            f'<path d="M0 28V20A20 20 0 0 1 20 0H{w - 20}A20 20 0 0 1 {w} 20V28Z" fill="{bar}"/>{dots}{inside}</g></g>')


def cursor(x, y, size, color, edge) -> str:
    return (f'<path transform="translate({x} {y}) scale({size / 100})" d="M8 4L86 44Q94 49 85 53L54 62L40 92Q35 100 30 91L2 12Q0 0 8 4Z" '
            f'fill="{color}" stroke="{edge}" stroke-width="9" stroke-linejoin="round"/>')


def svg(w: int, h: int, *parts: str) -> str:
    return f'<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 {w} {h}">{STYLE}{"".join(parts)}</svg>\n'


def scenes() -> dict[str, str]:
    r = random.Random("squawl scenes")
    b = lambda x, y, w, h, color, wobble=.12: blob(r, x, y, w, h, color, wobble)  # noqa: E731
    return {
        # You say something, it says something back.
        "talk": svg(900, 340, b(130, 330, 420, 260, SKY), b(800, 340, 480, 300, SKY), f'<g class="a">{b(262, 120, 210, 124, WHITE, .06)}{lines(206, 92, [112, 82, 98], SILVER)}</g>',
                    f'<g class="b">{b(650, 110, 224, 130, BLACK, .06)}{bars(582, 110, [24, 46, 70, 38, 62, 30, 52, 22], SKY)}</g>', squawl(452, 336, 212, (.5, -.35)),
                    b(70, 90, 44, 40, BLUE), b(842, 60, 30, 30, WHITE), b(392, 44, 24, 24, BLUE)),
        # Two others are chatting. Squawl naps.
        "quiet": svg(460, 340, b(90, 350, 300, 220, INK), b(400, 330, 240, 200, INK), f'<g class="a">{b(122, 226, 130, 168, WHITE, .05)}</g>', f'<g class="b">{b(262, 238, 120, 150, SKY, .05)}</g>',
                     f'<g class="c">{b(150, 78, 120, 68, PALE, .07)}{lines(112, 66, [74, 50], BLUE, 18)}</g>', f'<g class="a">{b(296, 108, 92, 58, WHITE, .07)}{lines(268, 102, [56], SKY)}</g>',
                     squawl(392, 338, 96, asleep=True)),
        # What's this?
        "point": svg(460, 340, b(390, 330, 330, 260, WHITE), b(52, 128, 130, 108, WHITE), squawl(196, 338, 206, (.75, -.6)),
                     "".join(f'<circle cx="{290 + i * 15}" cy="{156 - i * 15}" r="{4 + i * .8}" fill="{BLUE}"/>' for i in range(4)),
                     f'<g class="b">{cursor(340, 34, 92, BLACK, WHITE)}</g>', b(60, 300, 60, 50, SKY), b(300, 40, 22, 22, SKY)),
        # Browser, mail, spreadsheet, paint.
        "apps": svg(900, 340, b(120, 340, 520, 260, SKY), b(850, 250, 420, 300, SKY), b(470, 350, 360, 200, PALE),
                    window(40, 96, 232, 190, -8, WHITE, SILVER, lines(24, 52, [150, 110, 168, 90], SILVER, 24) + f'<rect x="24" y="148" width="72" height="24" rx="12" fill="{BLUE}"/>', "a"),
                    window(262, 34, 226, 196, 5, BLACK, INK, f'<rect x="38" y="62" width="150" height="96" rx="16" fill="{SILVER}"/><path d="M44 72L113 122L182 72" fill="none" stroke="{BLACK}" stroke-width="9" stroke-linejoin="round"/>'
                           f'<circle cx="188" cy="62" r="17" fill="{BLUE}"/>', "b"),
                    window(480, 108, 222, 186, -5, PALE, WHITE, "".join(f'<rect x="{20 + c * 47}" y="{48 + q * 32}" width="41" height="25" rx="7" fill="{BLUE if (c, q) in ((1, 1), (2, 2), (1, 3)) else WHITE}"/>' for c in range(4) for q in range(4)), "c"),
                    window(676, 44, 200, 182, 8, WHITE, SILVER, f'<circle cx="148" cy="66" r="15" fill="{BLUE}"/><path d="M14 166L72 88Q80 78 88 88L122 132L136 116Q144 108 152 118L186 166Z" fill="{BLACK}"/><path d="M60 104L72 88Q80 78 88 88L100 104L88 98L80 108L72 98Z" fill="{WHITE}"/>', "a"),
                    cursor(438, 214, 84, WHITE, BLACK)),
        # Squawl in the corner of a screen.
        "view": svg(640, 340, b(90, 330, 360, 240, PALE), b(590, 220, 300, 260, PALE), f'<rect x="92" y="30" width="456" height="272" rx="34" fill="{BLACK}"/><rect x="108" y="46" width="424" height="240" rx="22" fill="{WHITE}"/>'
                    f'<rect x="286" y="300" width="68" height="30" fill="{BLACK}"/><rect x="226" y="320" width="188" height="20" rx="10" fill="{BLACK}"/>',
                    lines(136, 76, [150, 110, 170], SILVER, 24), f'<rect x="136" y="160" width="130" height="92" rx="18" fill="{PALE}"/>',
                    f'<g class="a">{b(414, 120, 190, 84, BLACK, .04)}{lines(350, 100, [126, 92], SILVER)}</g>', squawl(470, 286, 104, (-.5, -.5))),
        # It's just code.
        "open": svg(640, 340, b(70, 330, 320, 260, INK), b(610, 210, 300, 240, INK),
                    *(f'<path d="{d}" fill="none" stroke="{SILVER}" stroke-width="22" stroke-linecap="round" stroke-linejoin="round"/>' for d in
                      ("M190 62Q146 62 146 106V140Q146 176 108 176Q146 176 146 212V246Q146 290 190 290", "M450 62Q494 62 494 106V140Q494 176 532 176Q494 176 494 212V246Q494 290 450 290")),
                    f'<g class="b">{squawl(320, 272, 178, (0, -.2))}</g>', f'<g class="a">{b(70, 70, 48, 42, SKY)}</g>', f'<g class="c">{b(582, 276, 56, 48, SKY)}</g>', b(232, 40, 22, 22, BLUE), b(420, 312, 26, 24, BLUE)),
        # The full-width banner. Keep the left half calm: words go there.
        "banner": svg(1600, 560, b(1180, 120, 250, 110, WHITE, .08), f'<g class="c">{b(700, 96, 180, 84, WHITE, .08)}</g>', b(1490, 250, 130, 120, WHITE, .08), b(1330, 560, 900, 520, SKY, .05),
                      squawl(1130, 520, 360, (-.75, -.15)), b(640, 620, 900, 330, WHITE, .04), b(1480, 640, 760, 380, BLACK, .05), b(180, 640, 720, 300, SKY, .05), b(1010, 660, 760, 260, PALE.replace("C9E4FF", "E1F0FF"), .04),
                      f'<g class="a">{b(1390, 170, 46, 42, BLUE)}</g>', b(900, 240, 30, 28, BLUE), b(1000, 70, 22, 22, BLACK), b(1300, 60, 26, 26, BLACK)),
    }


if __name__ == "__main__":
    out = ROOT / "web" / "scenes"
    out.mkdir(exist_ok=True)
    for name, drawing in scenes().items():
        (out / f"{name}.svg").write_text(drawing)
    print(f"Wrote {len(scenes())} scenes to web/scenes")
