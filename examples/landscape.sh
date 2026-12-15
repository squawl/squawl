#!/usr/bin/env bash
# Live demo: Squawl draws a landscape in KolourPaint while narrating what it does.
#
#   sudo apt install kolourpaint
#   ./examples/landscape.sh            # watch it draw (no confirmations, fast mode)
#   ./examples/landscape.sh --careful  # ask before each action instead
#
# Tip: Squawl only sees your primary monitor. Put this terminal on a second
# monitor (or keep it small in a corner) so the audience sees the narration
# and Squawl has the whole screen for painting.
set -euo pipefail

if ! command -v kolourpaint >/dev/null; then
  echo "KolourPaint isn't installed. Run: sudo apt install kolourpaint" >&2
  exit 1
fi

# Use the repo's virtualenv if there is one, else whatever `squawl` is on PATH.
here="$(cd "$(dirname "$0")/.." && pwd)"
squawl="$here/.venv/bin/squawl"; [[ -x "$squawl" ]] || squawl=squawl

flags=(--auto --fast --effort medium)
if [[ "${1:-}" == "--careful" ]]; then flags=(--effort medium); shift; fi

# Start the paint app ourselves so the demo gets straight to drawing.
kolourpaint >/dev/null 2>&1 &
sleep 3

"$squawl" "${flags[@]}" "KolourPaint is open. Maximize its window, then draw a simple landscape: \
a light blue sky, a yellow sun in the top corner, two or three green hills along the bottom, \
and a small house with a red roof and a door. Use the shape tools (rectangle, ellipse, polygon) \
and the fill bucket rather than freehand, and pick colors from the palette. \
Before each part, say in one short sentence what you're about to draw. \
Don't save the file. When you're done, describe the picture in two sentences." "$@"
