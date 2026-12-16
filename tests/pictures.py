"""Can the real model still read a folded picture? The same page is shown whole, folded, and simply shrunk to
the folded one's size. It has 24 checkboxes and 8 booking codes in small print.

    .venv/bin/python tests/pictures.py            ten different pages, about 50 cents

It uses your Anthropic key, so it costs money and isn't part of pytest. Results go to tests/results/.
"""

from __future__ import annotations

import argparse
import base64
import io
import json
import math
import random
import re
from concurrent.futures import ThreadPoolExecutor
from datetime import datetime, timezone
from pathlib import Path

from PIL import Image, ImageDraw, ImageFont

from squawl import __version__
from squawl.fold import Folded
from squawl.providers.common import DEFAULT_MODELS

NAMES = ("Lunch Parking Newsletter Invoice Reminder Badge Wifi Projector Coffee Taxi Receipt Backup Printing Vegetarian Window "
         "Aisle Early Late Quiet Pets Bikes Towels Locker Guide").split()
ASK = 'This is a screenshot. Answer with only JSON: {"ticked": [names of the ticked boxes], "codes": [the booking codes, top to bottom]}'


def page(seed: int) -> tuple[Image.Image, set[str], list[str]]:
    r = random.Random(seed)
    ticked = {n for n in NAMES if r.random() < 0.5}
    codes = ["".join(r.choice("ABCDEFGHJKLMNPQRSTUVWXYZ0123456789") for _ in range(7)) for _ in range(8)]
    img = Image.new("RGB", (1568, 882), "white")
    d = ImageDraw.Draw(img)
    big, small, title = (ImageFont.load_default(n) for n in (15, 12, 24))
    d.text((330, 60), "Extras", font=title, fill="black")
    for i, name in enumerate(NAMES):
        x, y = 330 + i % 3 * 300, 120 + i // 3 * 34
        d.rectangle((x, y, x + 13, y + 13), outline="#777777", fill="#1a73e8" if name in ticked else "white")
        if name in ticked:
            d.line((x + 3, y + 7, x + 6, y + 10, x + 11, y + 4), fill="white", width=2)
        d.text((x + 22, y - 2), name, font=big, fill="black")
    d.text((330, 430), "Booking codes", font=title, fill="black")
    for i, code in enumerate(codes):
        d.text((330, 480 + i * 24), f"{NAMES[i]}   {code}", font=small, fill="#555555")
    return img, ticked, codes


def tokens(img: Image.Image) -> int:
    return math.ceil(img.width / 28) * math.ceil(img.height / 28)


def shrunk(img: Image.Image, budget: int) -> Image.Image:
    scale = 1.0
    while tokens(small := img.resize((int(img.width * scale), int(img.height * scale)), Image.LANCZOS)) > budget:
        scale *= 0.99
    return small


def read(client, model: str, img: Image.Image) -> dict:
    buf = io.BytesIO()
    img.save(buf, "JPEG", quality=90, subsampling=0)
    picture = {"type": "image", "source": {"type": "base64", "media_type": "image/jpeg", "data": base64.b64encode(buf.getvalue()).decode()}}
    said = client.messages.create(model=model, max_tokens=4000, output_config={"effort": "low"},
                                  messages=[{"role": "user", "content": [picture, {"type": "text", "text": ASK}]}])
    return json.loads(re.search(r"\{.*\}", "".join(b.text for b in said.content if b.type == "text"), re.S)[0])


def main() -> None:
    import anthropic

    from squawl.providers import api_key

    p = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    p.add_argument("--pages", type=int, default=10)
    p.add_argument("--model", default=DEFAULT_MODELS["anthropic"])
    args = p.parse_args()
    client = anthropic.Anthropic(api_key=api_key("anthropic"))

    def one(job: tuple[int, str]) -> dict:
        seed, kind = job
        img, ticked, codes = page(seed)
        small = Folded(img).image
        shown = {"whole": img, "folded": small, "shrunk": shrunk(img, tokens(small))}[kind]
        said = read(client, args.model, shown)
        return {"page": seed, "kind": kind, "tokens": tokens(shown), "boxes": sum((n in said["ticked"]) == (n in ticked) for n in NAMES),
                "codes": sum(a == b for a, b in zip(said["codes"], codes))}

    with ThreadPoolExecutor(6) as pool:
        tries = list(pool.map(one, [(s, k) for s in range(args.pages) for k in ("whole", "folded", "shrunk")]))
    for kind in ("whole", "folded", "shrunk"):
        mine = [t for t in tries if t["kind"] == kind]
        print(f"{kind:7} {sum(t['tokens'] for t in mine) / len(mine):6.0f} tokens   boxes {sum(t['boxes'] for t in mine)} of {24 * len(mine)}   "
              f"codes {sum(t['codes'] for t in mine)} of {8 * len(mine)}")
    out = Path(__file__).parent / "results" / f"pictures-{datetime.now(timezone.utc):%Y%m%d-%H%M%S}.json"
    out.write_text(json.dumps({"version": __version__, "model": args.model, "tries": tries}, indent=1) + "\n")
    print(f"Saved {out}")


if __name__ == "__main__":
    main()
