"""Squawl the character: a simple, cute shape with one big shiny anime eye.
Squawl changes shape to match the device it's using (screen, phone, light bulb...)
and the eye shows what it's doing.

Three colors: blue, black and silver. Run:

    python art/character.py

Writes:
  art/squawl/*.svg            poses, for light backgrounds
  art/squawl/on-dark/*.svg    the same poses with silver marks, for dark backgrounds
  art/squawl/logo/*.svg       app icons, wordmarks and lockups
  art/preview.html            preview sheet
  art/live.html               the animated Squawl (from art/live.template.html)
  src/squawl/overlay/page.html  the same page, used by the app's on-screen overlay
"""

from __future__ import annotations

import json
import shutil
import sys
import subprocess
import math
from pathlib import Path

ART = Path(__file__).resolve().parent
ROOT = ART.parent
sys.path.insert(0, str(ART))
from glyphs import GLYPHS, X_HEIGHT  # noqa: E402  (the wordmark letters, from art/make_glyphs.py)
OUT = ART / "squawl"

BLUE = "#2E9BFF"
BLACK = "#0B0C10"
SILVER = "#E3E7EE"
PALETTE = {"Squawl blue": BLUE, "Black": BLACK, "Silver": SILVER}

BLOB = "M120 34 C180 34 214 76 214 130 C214 184 178 212 120 212 C62 212 26 184 26 130 C26 76 60 34 120 34Z"


# ---- Bodies: one per device. Each returns (svg, eye centre x, y, eye scale). ----------------------
# `ink` colors the parts that sit outside the blue body, so they can flip on dark backgrounds.
def blob(ink=BLACK):
    return f'<path d="{BLOB}" fill="{BLUE}"/>', 120, 118, 1.0


def screen(ink=BLACK):
    return f'<rect x="32" y="40" width="176" height="160" rx="46" fill="{BLUE}" transform="rotate(-6 120 120)"/>', 120, 116, .95


def phone(ink=BLACK):
    return (f'<rect x="68" y="18" width="104" height="204" rx="32" fill="{BLUE}"/>'
            f'<rect x="104" y="32" width="32" height="8" rx="4" fill="{BLACK}"/>'), 120, 112, .8


def bulb(ink=BLACK):
    d = "M120 20 C168 20 202 56 202 100 C202 132 184 150 168 166 L168 180 L72 180 L72 166 C56 150 38 132 38 100 C38 56 72 20 120 20Z"
    return (f'<path d="{d}" fill="{BLUE}"/>'
            f'<rect x="78" y="186" width="84" height="12" rx="6" fill="{ink}"/>'
            f'<rect x="88" y="204" width="64" height="12" rx="6" fill="{ink}"/>'), 120, 94, .9


def window(ink=BLACK):
    dots = "".join(f'<circle cx="{x}" cy="68" r="7" fill="{SILVER}"/>' for x in (56, 78, 100))
    return f'<rect x="20" y="40" width="200" height="164" rx="34" fill="{BLUE}"/>{dots}', 120, 132, .85


def bubble(ink=BLACK):
    d = ("M60 36 H180 C204 36 220 52 220 76 V144 C220 168 204 184 180 184 H104 L64 218 L70 184 H60 "
         "C36 184 20 168 20 144 V76 C20 52 36 36 60 36Z")
    return f'<path d="{d}" fill="{BLUE}"/>', 120, 110, .9


BODIES = {"blob": blob, "screen": screen, "phone": phone, "bulb": bulb, "window": window, "bubble": bubble}


# ---- The eye -----------------------------------------------------------------------------------
EYE_GROW = 1.3  # anime eyes are big


def heart(x, y, r):
    return (f"M{x:.1f} {y + .95 * r:.1f} C{x - 1.7 * r:.1f} {y - .1 * r:.1f} {x - .8 * r:.1f} {y - 1.4 * r:.1f} {x:.1f} {y - .45 * r:.1f} "
            f"C{x + .8 * r:.1f} {y - 1.4 * r:.1f} {x + 1.7 * r:.1f} {y - .1 * r:.1f} {x:.1f} {y + .95 * r:.1f}Z")


def eye(cx, cy, s=1.0, mode="open", look=(0, 0)):
    """One big anime eye. mode: open, wide, blink, happy, sleepy, oops, dizzy, love, wink."""
    s *= EYE_GROW
    x, y = cx + look[0] * s, cy + look[1] * s
    line = f'fill="none" stroke="{BLACK}" stroke-width="{11 * s:.1f}" stroke-linecap="round" stroke-linejoin="round"'
    if mode in ("open", "wide"):
        k = 1.18 if mode == "wide" else 1
        rx, ry = 25 * s * k, 35 * s * k
        return (f'<ellipse cx="{x:.1f}" cy="{y:.1f}" rx="{rx:.1f}" ry="{ry:.1f}" fill="{BLACK}"/>'
                f'<circle cx="{x - rx * .32:.1f}" cy="{y - ry * .4:.1f}" r="{rx * .42:.1f}" fill="{SILVER}"/>'
                f'<circle cx="{x + rx * .4:.1f}" cy="{y + ry * .38:.1f}" r="{rx * .17:.1f}" fill="{SILVER}"/>')
    if mode == "love":
        return (f'<path d="{heart(x, y, 26 * s)}" fill="{BLACK}"/>'
                f'<circle cx="{x - 12 * s:.1f}" cy="{y - 10 * s:.1f}" r="{6 * s:.1f}" fill="{SILVER}"/>')
    if mode == "blink":
        return f'<path d="M{cx - 26 * s:.1f} {cy:.1f} Q{cx:.1f} {cy + 22 * s:.1f} {cx + 26 * s:.1f} {cy:.1f}" {line}/>'
    if mode in ("happy", "wink"):
        return f'<path d="M{cx - 26 * s:.1f} {cy + 10 * s:.1f} Q{cx:.1f} {cy - 28 * s:.1f} {cx + 26 * s:.1f} {cy + 10 * s:.1f}" {line}/>'
    if mode == "sleepy":
        return f'<path d="M{cx - 24 * s:.1f} {cy + 6 * s:.1f} H{cx + 24 * s:.1f}" {line}/>'
    if mode == "oops":  # anime flustered: the one eye squeezed into a wobbly line
        return (f'<path d="M{cx - 34 * s:.1f} {cy:.1f} q{8.5 * s:.1f} {-14 * s:.1f} {17 * s:.1f} 0 t{17 * s:.1f} 0 '
                f't{17 * s:.1f} 0 t{17 * s:.1f} 0" {line}/>')
    if mode == "dizzy":
        pts, r = [], 28 * s
        for i in range(46):
            a, rr = i * .42, r * (1 - i / 46)
            pts.append(f"{cx + rr * math.cos(a):.1f},{cy + rr * math.sin(a):.1f}")
        return f'<polyline points="{" ".join(pts)}" fill="none" stroke="{BLACK}" stroke-width="{8 * s:.1f}" stroke-linecap="round" stroke-linejoin="round"/>'
    raise ValueError(mode)


# ---- Little marks around Squawl (all in `ink`) -------------------------------------------------------
def sp(x, y, r, ink):
    return (f'<path d="M{x} {y - r} Q{x} {y} {x + r} {y} Q{x} {y} {x} {y + r} Q{x} {y} {x - r} {y} Q{x} {y} {x} {y - r}Z" '
            f'fill="{ink}"/>')


def MARKS(ink):
    st = f'fill="none" stroke="{ink}" stroke-linecap="round" stroke-linejoin="round"'
    waves = "".join(
        f'<path class="w{i}" d="M{120 + g * (106 + d)} {124 - h} Q{120 + g * (121 + d)} 124 {120 + g * (106 + d)} {124 + h}" {st} stroke-width="8"/>'
        for g in (1, -1) for i, (d, h) in enumerate(((0, 22), (20, 38))))
    return {
        "waves": waves,
        "dots": "".join(f'<circle class="d{i}" cx="{x}" cy="{y}" r="{r}" fill="{ink}"/>'
                        for i, (x, y, r) in enumerate(((198, 34, 9), (220, 14, 7), (236, -2, 5)))),
        "bang": f'<path d="M204 -6 L200 34" {st} stroke-width="11"/><circle cx="198" cy="52" r="6.5" fill="{ink}"/>',
        "question": (f'<path d="M190 10 C190 -10 222 -10 222 10 C222 26 206 26 206 42" {st} stroke-width="10"/>'
                     f'<circle cx="206" cy="60" r="6" fill="{ink}"/>'),
        "sparkles": f'<g class="s0">{sp(18, 40, 14, ink)}</g><g class="s1">{sp(224, 30, 11, ink)}</g><g class="s2">{sp(230, 192, 8, ink)}</g>',
        "sweat": f'<path d="M196 50 C186 66 184 76 196 80 C208 76 206 66 196 50Z" fill="{SILVER}" stroke="{ink}" stroke-width="4"/>',
        # Anime "oops": a big sweat drop on the head and little shock lines.
        "oops": (f'<path class="drop" d="M200 22 C192 40 180 52 180 66 C180 78 189 87 200 87 C211 87 220 78 220 66 C220 52 208 40 200 22Z" '
                 f'fill="{SILVER}" stroke="{ink}" stroke-width="5" stroke-linejoin="round"/>'
                 f'<g class="shock"><path d="M40 40 L28 22" {st} stroke-width="7"/><path d="M64 26 L60 6" {st} stroke-width="7"/>'
                 f'<path d="M24 66 L6 58" {st} stroke-width="7"/></g>'),
        "zzz": (f'<path class="z0" d="M184 16 h22 l-22 24 h22" {st} stroke-width="7"/>'
                f'<path class="z1" d="M216 -10 h14 l-14 16 h14" {st} stroke-width="5"/>'),
        "rays": "".join(f'<path d="M{a} {b} L{c} {d}" {st} stroke-width="7"/>'
                        for a, b, c, d in ((24, 64, 8, 54), (216, 64, 232, 54), (12, 104, -6, 104), (228, 104, 246, 104))),
        "hearts": (f'<path class="h0" d="{heart(206, 30, 12)}" fill="{ink}"/>'
                   f'<path class="h1" d="{heart(30, 50, 9)}" fill="{ink}"/>'),
    }


def pose(body, mode="open", look=(0, 0), mark="", ink=BLACK):
    shape, cx, cy, s = BODIES[body](ink)
    return f'{shape}<g class="eye">{eye(cx, cy, s, mode, look)}</g>{MARKS(ink)[mark] if mark else ""}'


POSES = [
    # file, title, when Squawl shows it, body, eye, look, mark
    ("hello", "Hello", "Idle and ready.", "blob", "open", (-4, 0), ""),
    ("hey", "Hey Squawl!", "Heard its name.", "blob", "wide", (0, 0), "bang"),
    ("listening", "Listening", "Taking in what you say.", "blob", "open", (0, 0), "waves"),
    ("thinking", "Thinking", "Working out a plan.", "blob", "open", (10, -10), "dots"),
    ("speaking", "Speaking", "Talking back to you.", "bubble", "happy", (0, 0), ""),
    ("computer", "On your computer", "Using the mouse and keyboard.", "screen", "open", (10, 8), ""),
    ("browsing", "Browsing", "Working in a web page or app.", "window", "open", (-10, 6), ""),
    ("phone", "On your phone", "Tapping and swiping.", "phone", "open", (0, 8), ""),
    ("smart-home", "Smart home", "Lights, plugs, Home Assistant.", "bulb", "wide", (0, 0), "rays"),
    ("asking", "Asking", "Needs your OK first.", "blob", "open", (-8, -6), "question"),
    ("done", "Done!", "Task finished.", "blob", "happy", (0, 0), "sparkles"),
    ("oops", "Oops", "Something went wrong, or you stopped it.", "blob", "oops", (0, 0), "oops"),
    ("sleeping", "Sleeping", "Idle for a while, or offline.", "blob", "sleepy", (0, 0), "zzz"),
    ("love", "Love", "Thanks, sponsors, contributors.", "blob", "love", (0, 0), "hearts"),
    ("blink", "Blink", "Pair with Hello to animate a blink.", "blob", "blink", (0, 0), ""),
]


def svg(body, label, viewbox="-20 -24 280 260", width=280):
    vb = [float(v) for v in viewbox.split()]
    return (f'<svg xmlns="http://www.w3.org/2000/svg" viewBox="{viewbox}" width="{width}" height="{round(width * vb[3] / vb[2])}" '
            f'role="img" aria-label="{label}">\n{body}\n</svg>\n')


# ---- Logos -------------------------------------------------------------------------------------
def mini(x, y, w, mode="open", look=(0, 0)):
    """Squawl's blob with its eye, scaled to width w, top-left at x, y."""
    k = w / 188
    return (f'<g transform="translate({x - 26 * k:.2f} {y - 34 * k:.2f}) scale({k:.4f})">'
            f'<path d="{BLOB}" fill="{BLUE}"/>{eye(120, 118, 1, mode, look)}</g>')


def letters(color, a_style="squawl"):
    """The word 'squawl' in Sniglet ExtraBold outlines (art/glyphs.py), evenly spaced.
    a_style 'squawl': the a is the mascot; 'plain': the font's own a.
    Returns (svg, width, top, bottom): baseline at y=0, first letter's ink at x=0."""
    gap = 10  # ink-to-ink space between letters (the font's own spacing is uneven: 7 to 14)
    mascot_gap = 7  # round shapes look farther apart than they are, so tighter around the mascot
    parts, x, top, bottom = [], 0.0, 0.0, 0.0
    for ch in "squawl":
        if ch == "a" and a_style == "squawl":
            # A touch taller than the x-height and dipping below the baseline: round shapes need
            # that overshoot to look the same size as the letters.
            h = X_HEIGHT * 1.14
            w = h * 188 / 178
            x += mascot_gap - gap
            parts.append(mini(x, -h + X_HEIGHT * .04, w, look=(-2, 2)))
            x += w + mascot_gap
            top = min(top, -h)
            continue
        g = GLYPHS[ch]
        x0, y0, x1, y1 = g["ink"]
        parts.append(f'<path transform="translate({x - x0:.1f} 0)" d="{g["d"]}" fill="{color}"/>')
        x += (x1 - x0) + gap
        top, bottom = min(top, y0), max(bottom, y1)
    return "".join(parts), x - gap, top, bottom


def wordmark(color, a_style="squawl", bg=None, pad=26):
    body, w, top, bottom = letters(color, a_style)
    vb = (-pad, top - pad, w + 2 * pad, bottom - top + 2 * pad)
    back = f'<rect x="{vb[0]:.1f}" y="{vb[1]:.1f}" width="{vb[2]:.1f}" height="{vb[3]:.1f}" fill="{bg}"/>' if bg else ""
    return svg(back + body, "squawl", " ".join(f"{v:.1f}" for v in vb), 640)


def lockup(color, stacked=False, pad=26):
    """The mascot with the plain wordmark: side by side, or the mascot on top."""
    body, w, top, bottom = letters(color, "plain")
    if stacked:
        mh = 190
        mw = mh * 188 / 178
        content = mini((w - mw) / 2, top - 40 - mh, mw) + body
        t = top - 40 - mh
        vb = (-pad, t - pad, w + 2 * pad, bottom - t + 2 * pad)
        width = 400
    else:
        mh = 158  # about as tall as the 'l'
        mw = mh * 188 / 178
        gap = 46
        content = mini(0, -mh + 4, mw) + f'<g transform="translate({mw + gap:.1f} 0)">{body}</g>'
        w, top = mw + gap + w, min(top, -mh)
        vb = (-pad, top - pad, w + 2 * pad, bottom - top + 2 * pad)
        width = 800
    return svg(content, "Squawl", " ".join(f"{v:.1f}" for v in vb), width)


def logos():
    out = {}
    # App icons
    out["icon"] = ("App icon", svg(f'<rect width="512" height="512" rx="116" fill="{BLUE}"/>{eye(256, 256, 3.3)}', "Squawl", "0 0 512 512", 512))
    out["icon-black"] = ("Icon, black", svg(f'<rect width="512" height="512" rx="116" fill="{BLACK}"/>{mini(76, 92, 360)}', "Squawl", "0 0 512 512", 512))
    out["icon-silver"] = ("Icon, silver", svg(f'<rect width="512" height="512" rx="116" fill="{SILVER}"/>{mini(76, 92, 360)}', "Squawl", "0 0 512 512", 512))
    out["icon-wink"] = ("Icon, happy", svg(f'<rect width="512" height="512" rx="116" fill="{BLUE}"/>{eye(256, 256, 3.3, "happy")}', "Squawl", "0 0 512 512", 512))
    out["icon-peek"] = ("Icon, peeking", svg(
        f'<defs><clipPath id="sq"><rect width="512" height="512" rx="116"/></clipPath></defs>'
        f'<rect width="512" height="512" rx="116" fill="{BLACK}"/><g clip-path="url(#sq)">{mini(56, 196, 400, look=(0, -8))}</g>',
        "Squawl", "0 0 512 512", 512))
    # Wordmarks and lockups
    out["wordmark"] = ("Wordmark", wordmark(BLACK))
    out["wordmark-on-dark"] = ("Wordmark on dark", wordmark(SILVER))
    out["wordmark-plain"] = ("Wordmark, plain a", wordmark(BLACK, "plain"))
    out["wordmark-on-blue"] = ("Wordmark on blue", wordmark(SILVER, "plain", bg=BLUE))
    out["lockup"] = ("Lockup", lockup(BLACK))
    out["lockup-on-dark"] = ("Lockup on dark", lockup(SILVER))
    out["lockup-stacked"] = ("Stacked", lockup(BLACK, stacked=True))
    return out



def text(line, size, color, x=0.0, y=0.0):
    """A line of Sniglet at x-height `size`, baseline at y. Returns (svg, width)."""
    k, cx, parts = size / X_HEIGHT, 0.0, []
    for ch in line:
        g = GLYPHS[ch]
        if g["d"]:
            parts.append(f'<path transform="translate({x + cx * k:.1f} {y:.1f}) scale({k:.4f})" d="{g["d"]}" fill="{color}"/>')
        cx += g["advance"]
    return "".join(parts), cx * k


def share_image(rsvg):
    """web/og.png: the headline and a big Squawl on silver. Nothing else."""
    W, H = 1200, 630
    parts = [f'<rect width="{W}" height="{H}" fill="{SILVER}"/>']
    lines = ["Say \u201cHey Squawl.\u201d", "It does the rest."]
    size = 620 / max(text(line, 1, BLACK)[1] for line in lines)  # widest line fills 620 px
    gap = size * 2.5
    first = H / 2 - gap / 2 + size * .55  # center the two lines on the page
    for i, line in enumerate(lines):
        parts.append(text(line, size, BLACK, 90, first + i * gap)[0])
    shape, cx, cy, sc = BODIES["blob"](BLACK)
    parts.append(f'<g transform="translate(965 {H / 2}) rotate(-7) scale(1.55) translate(-120 -123)">'
                 f'{shape}<g>{eye(cx, cy, sc, "open", (-6, 2))}</g></g>')
    (ROOT / "web" / "og.svg").write_text(svg("".join(parts), "Squawl", f"0 0 {W} {H}", W))
    if rsvg:
        subprocess.run([rsvg, "-w", str(W), "-h", str(H), str(ROOT / "web" / "og.svg"), "-o", str(ROOT / "web" / "og.png")], check=True)


def favicons(rsvg):
    """Site icons in web/: SVG for modern browsers, PNGs and .ico for the rest."""
    icon = ART / "squawl" / "logo" / "icon.svg"
    site = ROOT / "web"
    shutil.copy(icon, site / "favicon.svg")
    if not rsvg:
        return
    for name, px in (("favicon-32.png", 32), ("apple-touch-icon.png", 180), ("icon-192.png", 192), ("icon-512.png", 512)):
        src = icon
        if name == "apple-touch-icon.png":  # iOS rounds the corners itself and dislikes transparency
            src = site / ".apple.svg"
            src.write_text(icon.read_text().replace('rx="116" ', ""))
        subprocess.run([rsvg, "-w", str(px), "-h", str(px), str(src), "-o", str(site / name)], check=True)
    (site / ".apple.svg").unlink(missing_ok=True)
    magick = shutil.which("convert")
    if magick:
        sizes = []
        for px in (16, 32, 48):
            out = site / f".ico-{px}.png"
            subprocess.run([rsvg, "-w", str(px), "-h", str(px), str(icon), "-o", str(out)], check=True)
            sizes.append(str(out))
        subprocess.run([magick, *sizes, str(site / "favicon.ico")], check=True)
        for f in sizes:
            Path(f).unlink()


def avatars():
    """Profile pictures for GitHub, LinkedIn, X, Discord, etc.

    Every site crops avatars to a circle (or a rounded square for organizations), and
    the square that fits inside that circle is 70.7% of the width: that's the safe zone.
    Squawl is drawn 58% wide, centered and nudged up 1% (its body is heavier at the bottom,
    so true center looks low), so it clears every crop with room to breathe. The
    background fills the whole square, so any crop shape looks intentional."""
    size, w = 1024, 0.58 * 1024
    h = w * 178 / 188
    x, y = (size - w) / 2, (size - h) / 2 - 0.01 * size
    out = {}
    for key, title, bg, mode in [
        ("avatar", "Avatar", SILVER, "open"),
        ("avatar-dark", "Avatar, dark", BLACK, "open"),
        ("avatar-happy", "Avatar, happy", SILVER, "happy"),
    ]:
        out[key] = (title, svg(f'<rect width="{size}" height="{size}" fill="{bg}"/>{mini(x, y, w, mode)}',
                               "Squawl", f"0 0 {size} {size}", 512))
    return out


DARK_LOGOS = {"wordmark-on-dark", "lockup-on-dark"}
BLUE_LOGOS = {"wordmark-on-blue"}


# ---- Preview sheet ------------------------------------------------------------------------------
PAGE = """<!DOCTYPE html>
<html lang="en"><head><meta charset="utf-8"><meta name="viewport" content="width=device-width, initial-scale=1">
<title>Squawl logos and art</title>
<!-- Generated by art/character.py. Edit that, not this file. -->
<style>
  body { margin: 0; background: #F3F4F6; color: #0B0C10; font: 16px/1.5 system-ui, -apple-system, "Segoe UI", Roboto, sans-serif; }
  main { max-width: 1180px; margin: 0 auto; padding: 48px 20px 64px; }
  header { display: flex; align-items: center; gap: 28px; flex-wrap: wrap; margin-bottom: 32px; }
  header .hero { width: 170px; animation: bob 2.4s ease-in-out infinite; }
  header .hero .eye { transform-box: fill-box; transform-origin: center; animation: blink 4.2s infinite; }
  @keyframes bob { 50% { transform: translateY(-8px) scale(1.02, .98); } }
  @keyframes blink { 0%, 92%, 100% { transform: scaleY(1); } 95% { transform: scaleY(.08); } }
  h1 { margin: 0 0 4px; font-size: 2rem; letter-spacing: -.02em; }
  header p { margin: 0; opacity: .7; max-width: 580px; }
  header a.live { display: inline-block; margin-top: 12px; background: #2E9BFF; color: #fff; padding: 8px 16px; border-radius: 999px;
                  text-decoration: none; font-weight: 600; }
  .swatches { display: flex; gap: 8px; margin-top: 12px; flex-wrap: wrap; }
  .swatches span { display: inline-flex; align-items: center; gap: 8px; background: #fff; border-radius: 999px; padding: 4px 12px 4px 4px; font-size: .85rem; }
  .swatches i { width: 22px; height: 22px; border-radius: 50%; border: 1px solid #0001; }
  .grid { display: grid; grid-template-columns: repeat(auto-fill, minmax(200px, 1fr)); gap: 16px; }
  .grid.wide { grid-template-columns: repeat(auto-fill, minmax(260px, 1fr)); }
  figure { margin: 0; background: #fff; border-radius: 22px; overflow: hidden; }
  figure div { display: flex; justify-content: center; align-items: center; padding: 18px 12px 4px; min-height: 150px; }
  figure.dark div { background: #0B0C10; }
  figure.blue div { background: #2E9BFF; }
  figure img { width: 80%; max-height: 190px; transition: transform .25s cubic-bezier(.34,1.6,.5,1); }
  figure.logo img { width: 70%; }
  figure:hover img { transform: translateY(-6px) scale(1.05, .95); }
  figcaption { padding: 10px 16px 16px; display: flex; flex-direction: column; gap: 2px; }
  figcaption span { font-size: .9rem; opacity: .65; }
  figcaption a { font-size: .78rem; color: inherit; font-family: ui-monospace, Menlo, monospace; margin-top: 4px; opacity: .8; }
  h2 { margin: 44px 0 6px; font-size: 1.3rem; }
  h2 + p { margin: 0 0 16px; opacity: .65; }
</style></head>
<body><main>
  <header><div class="hero"><!--HERO--></div>
    <div><h1>Meet Squawl</h1>
    <p>One big shiny eye on a simple shape. Squawl turns into whatever device it's using, and the eye shows how it's doing.</p>
    <div class="swatches"><!--SWATCHES--></div>
    <a class="live" href="live.html">See Squawl move &rarr;</a></div>
  </header>
  <div class="grid">
<!--CARDS-->
  </div>
  <h2>On dark backgrounds</h2>
  <p>The marks around Squawl (! ? Zzz, waves, sparkles) turn silver so they stay visible. In the app Squawl does this by itself.</p>
  <div class="grid">
<!--DARK-->
  </div>
  <h2>Logos</h2>
  <p>App icons, wordmarks and lockups. In the wordmark, the &ldquo;a&rdquo; is Squawl.</p>
  <div class="grid wide">
<!--LOGOS-->
  </div>
</main></body></html>
"""


def card(src, title, desc="", cls=""):
    c = f' class="{cls}"' if cls else ""
    d = f"<span>{desc}</span>" if desc else ""
    return (f'<figure{c}><div><img src="../art/{src}" alt="Squawl: {title}"></div>'
            f'<figcaption><b>{title}</b>{d}<a href="../art/{src}" download>{src}</a></figcaption></figure>')


def main():
    for d in (OUT, OUT / "on-dark", OUT / "logo", OUT / "avatar"):
        d.mkdir(parents=True, exist_ok=True)
        for old in [*d.glob("*.svg"), *d.glob("*.png")]:
            old.unlink()

    cards, dark = [], []
    for key, title, desc, body, mode, look, mark in POSES:
        (OUT / f"{key}.svg").write_text(svg(pose(body, mode, look, mark), f"Squawl: {title}"))
        (OUT / "on-dark" / f"{key}.svg").write_text(svg(pose(body, mode, look, mark, ink=SILVER), f"Squawl: {title}"))
        cards.append(card(f"squawl/{key}.svg", title, desc))
        if mark or body == "bulb":
            dark.append(card(f"squawl/on-dark/{key}.svg", title, cls="dark"))

    logo_cards = []
    for key, (title, content) in logos().items():
        (OUT / "logo" / f"{key}.svg").write_text(content)
        cls = "logo dark" if key in DARK_LOGOS else "logo blue" if key in BLUE_LOGOS else "logo"
        logo_cards.append(card(f"squawl/logo/{key}.svg", title, cls=cls))

    # Avatars: SVG, plus PNGs ready to upload (needs rsvg-convert, from librsvg).
    rsvg = shutil.which("rsvg-convert")
    for key, (title, content) in avatars().items():
        path = OUT / "avatar" / f"{key}.svg"
        path.write_text(content)
        if rsvg:
            for px in (1024, 400):
                subprocess.run([rsvg, "-w", str(px), "-h", str(px), str(path), "-o", str(path.with_name(f"{key}-{px}.png"))], check=True)
        logo_cards.append(card(f"squawl/avatar/{key}.svg", title, "1024 × 1024, PNGs at 1024 and 400" if rsvg else "", cls="logo"))

    # Share image for links (1200 x 630, the size Open Graph and X expect), plus favicons.
    share_image(rsvg)
    favicons(rsvg)

    hero = svg(pose("blob", look=(-4, 0)), "Squawl").replace('width="280" height="260" ', 'width="100%" ')
    swatches = "".join(f'<span><i style="background:{v}"></i>{k} <code>{v}</code></span>' for k, v in PALETTE.items())
    page = (PAGE.replace("<!--CARDS-->", "\n".join(cards)).replace("<!--DARK-->", "\n".join(dark))
            .replace("<!--LOGOS-->", "\n".join(logo_cards)).replace("<!--HERO-->", hero).replace("<!--SWATCHES-->", swatches))
    (ART / "preview.html").write_text(page.replace("../art/", ""))

    # Data for the animated page: every body, every eye, every mark (marks in currentColor).
    data = {
        "bodies": {k: dict(zip(("svg", "ex", "ey", "s"), f("currentColor"), strict=True)) for k, f in BODIES.items()},
        "eyes": {k: {m: eye(b["ex"], b["ey"], b["s"], m) for m in ("blink", "happy", "sleepy", "oops", "dizzy", "love")}
                 for k, b in ((k, dict(zip(("svg", "ex", "ey", "s"), f(), strict=True))) for k, f in BODIES.items())},
        "marks": MARKS("currentColor"),
        "grow": EYE_GROW,
        "colors": {"blue": BLUE, "black": BLACK, "silver": SILVER},
    }
    live = (ART / "live.template.html").read_text().replace("/*DATA*/null", json.dumps(data))
    (ART / "live.html").write_text(live)
    (ROOT / "src" / "squawl" / "overlay" / "page.html").write_text(live)  # the app's on-screen Squawl
    print(f"Wrote {len(POSES)} poses (+ on-dark), {len(logos())} logos, art/preview.html and art/live.html")


if __name__ == "__main__":
    main()
