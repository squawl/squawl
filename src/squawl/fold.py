"""Fold the empty parts of a screenshot away.

You pay for a picture by its area, one token for every 28x28 pixels, whatever is in them. Most of a
screen is margins and gaps, so:

1. A row that looks like the one above it says nothing new. Of a long run of those only the two ends are kept.
   The same goes for columns. Nothing is resized, so small print stays as sharp as it was.
2. A column has to be empty from top to bottom before it can go, and one toolbar is enough to prevent that. So the
   picture is cut into strips first, where that saves the most, and every strip folds its own columns.

3. Most of what's left is often another window, the wallpaper or a dock. After the first picture only the app in
   front and what has changed since count, so menus and pop-ups do too. The rest goes when it's in the way.

An empty box with a frame around it, like a canvas, is something, not a gap. It keeps its size.

Each row and column that's left knows its place on the screen. A position in the picture is looked up there.
"""

from __future__ import annotations

import numpy as np
from PIL import Image, ImageChops


Box = tuple[float, float, float, float]  # left, top, right, bottom
GAP = 14  # pixels kept at each end of a fold, so things don't run into each other
FIELD = 26  # the middle of a wide button or text field is this close to its edge
EXACT = 8  # this many of them, next to something, keep their true place. The rest share out what was folded
FAINT = 6  # smaller differences are gradients and noise
STRIPS = 4  # at most
WORTH = 0.06  # a cut has to make the picture this much narrower
BAND = 40  # this many empty rows are enough to cut in
SMALLEST = 168  # pixels, either way
CHANGED = 24  # and this is a change worth showing
CELL = 16  # how finely to look for empty boxes
BOX = (240, 160)  # smaller ones are fields and buttons


def _differ(a: Image.Image, b: Image.Image, limit: int) -> np.ndarray:
    """Where any of the three colors is further apart than that. Pillow does this twice as fast as numpy."""
    red, green, blue = ImageChops.difference(a, b).split()
    return np.asarray(ImageChops.lighter(ImageChops.lighter(red, green), blue)) > limit


def _folds(active: np.ndarray) -> list[tuple[int, int]]:
    """The runs that can go, between lines where something happens."""
    at = np.flatnonzero(active)
    return [(a + 1 + GAP, b - GAP) for a, b in zip([-1, *at.tolist()], [*at.tolist(), len(active)]) if b - a - 1 > 2 * GAP]


def _stay(n: int, folds: list[tuple[int, int]]) -> np.ndarray:
    stay = np.ones(n, bool)
    for a, b in folds:
        stay[a:b] = False
    return np.flatnonzero(stay)


def _places(stay: np.ndarray, folds: list[tuple[int, int]]) -> np.ndarray:
    """Where each line that stayed is on the screen. The middle of what's left of a gap is the middle of the gap,
    so a click on an empty field or page lands where it was meant."""
    places = stay.astype(float)
    for a, b in folds:
        i = int(np.searchsorted(stay, a))  # the first line after the fold
        lo, hi = max(0, i - GAP + EXACT), min(len(stay), i + GAP - EXACT)
        places[lo:hi] = np.linspace(stay[lo], stay[hi - 1], hi - lo)
    return places


def _boxes(busy: np.ndarray) -> list[tuple[int, int, int, int]]:
    """Empty boxes with something on all four sides: patches of empty cells that fill their rectangle."""
    h, w = busy.shape[0] // CELL, busy.shape[1] // CELL
    full = busy[:h * CELL, :w * CELL].reshape(h, CELL, w, CELL).any((1, 3)).ravel().tolist()
    found = []
    for start in range(h * w):
        if full[start]:
            continue
        full[start], patch, i = True, [start], 0
        while i < len(patch):
            c, i = patch[i], i + 1
            for n, ok in ((c - 1, c % w), (c + 1, (c + 1) % w), (c - w, c >= w), (c + w, c < (h - 1) * w)):
                if ok and not full[n]:
                    full[n] = True
                    patch.append(n)
        if len(patch) * CELL * CELL < BOX[0] * BOX[1] / 2:
            continue
        xs, ys = [c % w for c in patch], [c // w for c in patch]
        x0, y0, x1, y1 = min(xs), min(ys), max(xs) + 1, max(ys) + 1
        framed = x0 > 0 and y0 > 0 and x1 < w and y1 < h and len(patch) > 0.95 * (x1 - x0) * (y1 - y0)
        if framed and (x1 - x0 + 1) * CELL >= BOX[0] and (y1 - y0 + 1) * CELL >= BOX[1]:
            found.append((x0 * CELL, y0 * CELL, x1 * CELL, y1 * CELL))
    return found


class Folded:
    """What the model sees, and the way back to the screenshot."""

    def __init__(self, shot: Image.Image, matters: np.ndarray | None = None) -> None:
        shot = shot.convert("RGB")
        a, (w, h) = np.asarray(shot), shot.size
        self._new_row, self._new_col = np.zeros((h, w), bool), np.zeros((h, w), bool)
        self._new_row[1:] = _differ(shot.crop((0, 1, w, h)), shot.crop((0, 0, w, h - 1)), FAINT)
        self._new_col[:, 1:] = _differ(shot.crop((1, 0, w, h)), shot.crop((0, 0, w - 1, h)), FAINT)
        if matters is not None:
            self._new_row &= matters
            self._new_col &= matters
        self.boxes = boxes = _boxes(self._new_row | self._new_col)
        busy = self._new_row.any(1)
        for _, y0, _, y1 in boxes:
            busy[y0:y1] = True
        at = np.flatnonzero(busy).tolist()
        empty = {(x + y) // 2 for x, y in zip([0, *at], [*at, h]) if y - x >= BAND}
        edges = set(np.flatnonzero(self._new_row.mean(1) > 0.9).tolist())  # a line right across, like under a toolbar
        spots = [c for c in empty | edges if 20 < c < h - 20]
        folds: dict[tuple[int, int], list[tuple[int, int]]] = {}

        def width(cuts: list[int]) -> int:
            for top, end in zip(cuts, cuts[1:]):
                if (top, end) not in folds:
                    active = self._new_col[top:end].any(0)
                    for x0, y0, x1, y1 in boxes:
                        active[x0:x1] |= y0 < end and y1 > top
                    folds[top, end] = _folds(active)
            return max(w - sum(b - a for a, b in folds[p]) for p in zip(cuts, cuts[1:]))

        cuts = [0, h]
        wide = width(cuts)
        while len(cuts) <= STRIPS:
            narrow, c = min(((width(sorted([*cuts, c])), c) for c in spots if c not in cuts), default=(wide, 0))
            if narrow > wide * (1 - WORTH):
                break
            wide, cuts = narrow, sorted([*cuts, c])

        row_folds = _folds(busy)
        rows = _stay(h, row_folds)
        self.rows = _places(rows, row_folds)
        self.cuts = cuts
        self.tops = np.searchsorted(rows, cuts[:-1])  # each strip's first row in the picture
        self.columns, parts = [], []
        for i, p in enumerate(zip(cuts, cuts[1:])):
            cols = _stay(w, folds[p])
            self.columns.append(_places(cols, folds[p]))
            part = a[rows[(rows >= p[0]) & (rows < p[1])]][:, cols]
            parts.append(np.pad(part, ((0, 0), (0, max(wide, SMALLEST) - len(cols)), (0, 0)), mode="edge"))
        whole = np.concatenate(parts)
        self.image = Image.fromarray(np.pad(whole, ((0, max(0, SMALLEST - len(whole))), (0, 0), (0, 0)), mode="edge"))
        self._w = w

    def _strip(self, y: float) -> int:
        return max(0, int(np.searchsorted(self.tops, y, "right")) - 1)

    def to_screen(self, x: float, y: float) -> tuple[float, float]:
        cols = self.columns[self._strip(y)]
        return float(cols[int(np.clip(x, 0, len(cols) - 1))]), float(self.rows[int(np.clip(y, 0, len(self.rows) - 1))])

    def to_picture(self, x: float, y: float) -> tuple[float, float]:
        i = min(len(self.columns), int(np.searchsorted(self.cuts, y, "right"))) - 1
        cols = self.columns[max(0, i)]
        return min(int(np.searchsorted(cols, x)), len(cols) - 1), min(int(np.searchsorted(self.rows, y)), len(self.rows) - 1)

    def on_something(self, x: float, y: float, reach: int = EXACT) -> bool:
        x, y = self.to_screen(x, y)
        here = np.s_[max(0, int(y) - reach):int(y) + reach, max(0, int(x) - reach):int(x) + reach]
        return bool(self._new_row[here].any() or self._new_col[here].any())

    def in_a_box(self, x: float, y: float) -> bool:
        """Is this spot of the screen in an empty box? Those keep their size, so it's fine to draw in them."""
        return any(x0 <= x <= x1 and y0 <= y <= y1 for x0, y0, x1, y1 in self.boxes)

    def exact(self, points: list) -> bool:
        """Can these be drawn or dragged between as they are? Yes if each is on something, or nothing was folded between them."""
        if all(self.on_something(*p) for p in points):
            return True
        xs, ys = [p[0] for p in points], [p[1] for p in points]
        a, b = self.to_screen(min(xs), min(ys)), self.to_screen(max(xs), max(ys))
        return (len(points) > 1 and self._strip(min(ys)) == self._strip(max(ys))
                and abs(b[0] - a[0] - (max(xs) - min(xs))) < 3 and abs(b[1] - a[1] - (max(ys) - min(ys))) < 3)


def _changed(now: Image.Image, before: Image.Image) -> np.ndarray:
    """Where the two differ, in whole cells and the ones around them."""
    wide, high = now.size
    h, w = -(-high // CELL), -(-wide // CELL)  # rounded up, so the edges are in there
    differ = np.zeros((h * CELL, w * CELL), bool)
    differ[:high, :wide] = _differ(now, before, CHANGED)
    cells = np.pad(differ.reshape(h, CELL, w, CELL).any((1, 3)), 1)
    near = np.zeros((h, w), bool)
    for dy in range(3):
        for dx in range(3):
            near |= cells[dy:dy + h, dx:dx + w]
    return near.repeat(CELL, 0).repeat(CELL, 1)[:high, :wide].copy()


class Fold:
    """Folds one picture after another, and remembers the last one to see what changed."""
    note = ("Screenshots leave out empty parts of the screen. After the first in a task, they show the app in front and what "
            "changed. Take two in a row to see everything. So every picture has its own positions: only use those of the last one, "
            "and after opening another page or window, look before you click there")
    _last: Image.Image | None = None

    def view(self, screenshot: Image.Image, front: list[Box] | None) -> Folded:
        """`front` is where the app in front is. None shows everything: at the start of a task, or when the model looks twice in a row."""
        now, before = screenshot.convert("RGB"), self._last
        self._last = now
        if front is None or before is None or before.size != now.size:
            return Folded(screenshot)
        matters = _changed(now, before)
        for x0, y0, x1, y1 in front:
            matters[max(0, int(y0)):max(0, int(y1) + 1), max(0, int(x0)):max(0, int(x1) + 1)] = True
        return Folded(screenshot, matters)
