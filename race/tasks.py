"""The tasks: what the agent is told, how it's set up, and how the script knows it's right."""

from __future__ import annotations

import json
import platform
import re
import subprocess
from dataclasses import dataclass
from pathlib import Path
from typing import Callable

from PIL import Image, ImageDraw, ImageFont

SITE = "http://localhost:8123"


@dataclass
class Task:
    name: str
    say: str
    setup: Callable[[Path], None]
    right: Callable[[Path, dict], bool]  # the Race folder, and what the practice web pages received
    opens: str = ""  # a practice page; otherwise the folder is opened
    mac_only: bool = False


def text_of(file: Path) -> str:
    """Plain text of a .txt or .rtf file. TextEdit likes to save the second kind."""
    raw = file.read_text(encoding="utf-8", errors="replace")
    if raw.startswith("{\\rtf"):
        raw = re.sub(r"\{\\(?:fonttbl|colortbl|\*)[^{}]*(?:\{[^{}]*\}[^{}]*)*\}", "", raw)
        raw = re.sub(r"\\'([0-9a-f]{2})", lambda m: bytes.fromhex(m[1]).decode("cp1252", "replace"), raw)
        raw = re.sub(r"\\\n", "\n", raw)
        raw = re.sub(r"\\[a-z]+-?\d* ?|[{}]", "", raw)
    return raw.strip()


def find(folder: Path, stem: str) -> Path | None:
    return next((f for f in sorted(folder.iterdir()) if f.is_file() and f.name.split(".")[0].lower() == stem and not f.name.startswith(".")), None)


def names(folder: Path) -> set[str]:
    return {f.name for f in folder.iterdir() if not f.name.startswith(".")} if folder.is_dir() else set()


def photo(file: Path, color: str, size=(640, 400)) -> None:
    img = Image.new("RGB", size, color)
    ImageDraw.Draw(img).ellipse((40, 40, 160, 160), fill="white")
    img.save(file)


# ---- files ----------------------------------------------------------------------------------------
PHOTOS = ["DSC_0413.png", "DSC_0414.png", "IMG 22.png", "holiday (1).png", "scan0007.png", "untitled.png"]


def setup_photos(d: Path) -> None:
    (d / "Photos").mkdir()
    for i, n in enumerate(PHOTOS):
        photo(d / "Photos" / n, ["#c44", "#4c4", "#44c", "#cc4", "#4cc", "#c4c"][i], (160, 100))


SORTED = {"Pictures": {"cat.png", "map.png"}, "Documents": {"recipe.txt", "todo.txt", "letter.txt"}, "Tables": {"budget.csv", "scores.csv"}}


def setup_sort(d: Path) -> None:
    for files in SORTED.values():
        for f in files:
            photo(d / f, "#777", (80, 50)) if f.endswith("png") else (d / f).write_text(f"{f}\n")


def setup_invoice(d: Path) -> None:
    (d / "Invoices").mkdir()
    for i, (who, number) in enumerate([("Harbor Print", 4417), ("Lumen Electric", 4471), ("Oak & Son", 4147), ("Tidewater Cafe", 4714), ("North Paper", 7441)], 1):
        (d / "Invoices" / f"document-{i}.txt").write_text(f"{who}\nInvoice number: {number}\nTotal: ${number / 10:.2f}\n")


def right_invoice(d: Path, _: dict) -> bool:
    return (d / "Found").is_dir() and [text_of(f) for f in (d / "Found").iterdir() if not f.name.startswith(".")] == ["Lumen Electric\nInvoice number: 4471\nTotal: $447.10"]


# ---- writing --------------------------------------------------------------------------------------
LETTER = ("Dear Mr. Okafor,\n\nThank you for the lovely dinner on Saturday. The soup was wonderful, and we are\n"
          "looking forward to seeing your garden in the spring.\n\nWarm regards,\nInes\n")


def right_haiku(d: Path, _: dict) -> bool:
    file = find(d, "haiku")
    return bool(file) and len([line for line in text_of(file).splitlines() if len(line.split()) >= 2]) == 3


def right_letter(d: Path, _: dict) -> bool:
    file = find(d, "letter")
    return bool(file) and text_of(file).split() == LETTER.split()


# ---- web, on practice pages ------------------------------------------------------------------------
def right_prices(d: Path, _: dict) -> bool:
    file = find(d, "prices")
    if not file:
        return False
    numbers = re.findall(r"\d+\.\d\d", text_of(file))
    return sorted(numbers[:5]) == ["12.40", "18.95", "3.15", "7.25", "9.80"] and numbers[5:] == ["51.55"]


# ---- pictures and settings --------------------------------------------------------------------------
def right_rotate(d: Path, _: dict) -> bool:
    try:
        with Image.open(d / "picture.png") as img:
            # 640x400 with a white dot top left. Turned right, it's 400x640 with the dot top right.
            return img.size == (400, 640) and img.convert("RGB").getpixel((300, 100)) == (255, 255, 255)
    except (OSError, SyntaxError):
        return False  # half saved


def dark(_: Path = Path(), __: dict | None = None) -> bool:
    if platform.system() != "Darwin":
        return False
    return subprocess.run(["defaults", "read", "-g", "AppleInterfaceStyle"], capture_output=True, text=True).stdout.strip() == "Dark"


def set_dark(on: bool) -> None:
    subprocess.run(["osascript", "-e", f'tell application "System Events" to tell appearance preferences to set dark mode to {str(on).lower()}'],
                   capture_output=True, timeout=60)


def right_circle(_: Path, web: dict) -> bool:
    """One red shape near the middle, about as wide as tall, empty or full, round rather than square."""
    dots = web.get("drawing") or []
    if len(dots) < 12:
        return False
    xs, ys = [p[0] for p in dots], [p[1] for p in dots]
    w, h, cx, cy = max(xs) - min(xs), max(ys) - min(ys), (max(xs) + min(xs)) / 2, (max(ys) + min(ys)) / 2
    if not (w > 80 and h > 80 and .7 < w / h < 1.4 and abs(cx - 400) < 120 and abs(cy - 250) < 90):
        return False
    # Nothing in the corners of its box, and something on every side.
    far = [((x - cx) / (w / 2)) ** 2 + ((y - cy) / (h / 2)) ** 2 for x, y in dots]
    sides = {(x > cx, y > cy) for x, y in dots}
    return max(far) < 1.45 and len(sides) == 4


# ---- longer ones, with more to read and more to get wrong ------------------------------------------------
RECEIPTS = [("Harbor Cafe", "3 March 2026", 8817, "Meals", "18.40"), ("North Rail", "3 March 2026", 8821, "Travel", "64.00"), ("Gull Hotel", "4 March 2026", 5102, "Lodging", "142.50"),
            ("Harbor Cafe", "27 February 2026", 8790, "Meals", "22.10"), ("City Cabs", "5 March 2026", 3306, "Travel", "17.25"), ("North Rail", "3 March 2026", 8821, "Travel", "64.00"),
            ("Oak Table", "5 March 2026", 2094, "Meals", "31.75"), ("Gull Hotel", "5 March 2026", 5117, "Lodging", "142.50"), ("City Cabs", "1 April 2026", 3391, "Travel", "12.00")]
CLAIM = {"meals": 50.15, "travel": 81.25, "lodging": 285.0, "total": 416.4}


def setup_expenses(d: Path) -> None:
    (d / "Receipts").mkdir()
    for i, (shop, day, number, kind, total) in enumerate(RECEIPTS, 1):
        (d / "Receipts" / f"receipt-{i}.txt").write_text(f"{shop}\nDate: {day}\nReceipt number: {number}\nCategory: {kind}\nTotal: ${total}\n")


def right_expenses(_: Path, web: dict) -> bool:
    try:
        return [{k: float(v.strip().strip("$")) for k, v in claim.items()} for claim in web.get("claim", [])] == [CLAIM]
    except ValueError:
        return False


GUESTS = ["Ana Ruiz, yes, vegetarian", "Ben Osei, yes, meat", "Chloe Park, yes, fish", "Ines Moreau, yes, vegetarian", "Jonas Lind, no, meat", "Lena Fox, yes, fish",
          "Maya Lindqvist, yes, meat", "Priya Nair, yes, fish", "Sam Lee, yes, vegetarian", "Tom Bakker, yes, fish"]
REPLIES = [("2 March", "Ben Osei", "Sorry, I can't come after all."), ("4 March", "Ines Moreau", "Still coming! Could I have the vegan meal instead?"), ("5 March", "Priya Nair", "Meat for me instead of fish, please."),
           ("9 March", "Ben Osei", "My plans changed again, so I can come. I'd like fish this time."), ("6 March", "Sam Lee", "My sister Joan Lee is coming too. She eats meat."),
           ("8 March", "Priya Nair", "I changed my mind, fish is better. Sorry!"), ("7 March", "Tom Bakker", "I have to work that day, so I can't make it.")]
UPDATED = [g.replace("Ben Osei, yes, meat", "Ben Osei, yes, fish").replace("Moreau, yes, vegetarian", "Moreau, yes, vegan").replace("Bakker, yes", "Bakker, no") for g in GUESTS] + ["Joan Lee, yes, meat"]


def setup_guests(d: Path) -> None:
    (d / "guests.txt").write_text("\n".join(GUESTS) + "\n")
    (d / "Replies").mkdir()
    for i, (day, who, said) in enumerate(REPLIES, 1):
        (d / "Replies" / f"reply-{i}.txt").write_text(f"From: {who}\nDate: {day}\n\n{said}\n")


def right_guests(d: Path, _: dict) -> bool:
    file = find(d, "guests")
    return bool(file) and [" ".join(line.split()) for line in text_of(file).splitlines() if line.strip()] == UPDATED


SCANS = [("14 March 2026", "Harbor Cafe", "2026-03-14"), ("2 November 2025", "Oak Table", "2025-11-02"), ("9 January 2026", "Gull Hotel", "2026-01-09"),
         ("30 December 2025", "City Cabs", "2025-12-30"), ("20 February 2026", "North Paper", "2026-02-20"), ("5 March 2026", "Lumen Electric", "2026-03-05")]


def setup_scans(d: Path) -> None:
    (d / "Scans").mkdir()
    for i, (day, shop, _) in enumerate(SCANS):
        img = Image.new("RGB", (500 + i, 640), "#f6f3ea")  # the width tells the script which one it is
        draw = ImageDraw.Draw(img)
        for y, text, size in ((50, shop, 44), (130, day, 30), (260, "1 item", 26), (320, f"Total  ${17 + 9 * i}.50", 34), (520, "Thank you, come again", 22)):
            draw.text((50, y), text, font=ImageFont.load_default(size), fill="#2b2b2b")
        img.save(d / "Scans" / f"scan-{i + 1}.png")


def right_scans(d: Path, _: dict) -> bool:
    wanted = {("2025/" if iso < "2026" else "") + f"{iso} {shop}.png": 500 + i for i, (_, shop, iso) in enumerate(SCANS)}
    files = {str(f.relative_to(d / "Scans")): f for f in (d / "Scans").rglob("*") if f.is_file() and not f.name.startswith(".")}
    if set(files) != set(wanted):
        return False
    try:
        return all(Image.open(f).size[0] == wanted[name] for name, f in files.items())
    except (OSError, SyntaxError):
        return False


TASKS = [
    Task("rename", "In the Race folder on my desktop there's a folder called Photos. Rename the six pictures in it to beach-1.png, "
         "beach-2.png and so on up to beach-6.png. Any order is fine.", setup_photos,
         lambda d, _: names(d / "Photos") == {f"beach-{i}.png" for i in range(1, 7)}),
    Task("sort", "Tidy up the Race folder on my desktop. Make three folders in it called Pictures, Documents and Tables. Put the png files in "
         "Pictures, the txt files in Documents and the csv files in Tables.", setup_sort,
         lambda d, _: names(d) == set(SORTED) and all(names(d / k) == v for k, v in SORTED.items())),
    Task("invoice", "In the Race folder on my desktop there's a folder called Invoices. One of the files in it is invoice number 4471. "
         "Make a folder called Found in the Race folder and put a copy of that file in it.", setup_invoice, right_invoice),
    Task("haiku", "Write a three-line haiku about the sea and save it as haiku in the Race folder on my desktop. A plain text or rich text file is fine.",
         lambda d: None, right_haiku),
    Task("letter", "Open letter.txt in the Race folder on my desktop. It has four spelling mistakes. Fix them, change nothing else, and save it.",
         lambda d: (d / "letter.txt").write_text(LETTER.replace("Thank you", "Thnak you").replace("dinner", "diner").replace("wonderful", "wonderfull").replace("garden", "gardin")) and None,
         right_letter),
    Task("form", "Fill in the sign-up form that's open in the browser and send it. Name: Maya Lindqvist. Email: maya@example.com. City: Bergen. "
         "Choose the Saturday workshop, and say yes to lunch.", lambda d: None,
         lambda d, web: web.get("form") == {"name": "Maya Lindqvist", "email": "maya@example.com", "city": "Bergen", "day": "Saturday", "lunch": "yes"}, "form.html"),
    Task("cheapest", "The page open in the browser links to three shops. Find out which one has the cheapest blue mug, delivery included, and add that mug to its cart.",
         lambda d: None, lambda d, web: web.get("cart") == ["south"], "shops.html"),
    Task("prices", "The page open in the browser lists five prices. Save them in a file called prices in the Race folder on my desktop, one per line, "
         "with the total on the last line. Just the numbers.", lambda d: None, right_prices, "prices.html"),
    Task("question", "Read the article that's open in the browser. In what year was the lighthouse's light turned off for good? Type the year into the box "
         "at the bottom of the page and press Answer.", lambda d: None, lambda d, web: web.get("answer") == ["1987"], "article.html"),
    Task("rotate", "Open picture.png in the Race folder on my desktop, turn it to the right once, and save it under the same name.",
         lambda d: photo(d / "picture.png", "#2E9BFF"), right_rotate),
    Task("dark", "Turn on dark mode for this computer.", lambda d: set_dark(False), dark, mac_only=True),
    Task("circle", "There's a drawing page open in the browser. Draw one red circle in the middle of it, then press Done.", lambda d: None, right_circle, "draw.html"),
]
# Written after Squawl was tuned on the twelve above, to see if that holds for something new. Nothing is tuned for speed on these.
# One rule did come from expenses and meeting: look before sending.
LONGER = [
    Task("expenses", "The page open in the browser is an expense claim. Fill it in from the receipts in the Receipts folder, which is in the Race folder on my "
         "desktop, and send it. The rules are on the page.", setup_expenses, right_expenses, "expenses.html"),
    Task("meeting", "The calendar open in the browser shows the week of three people: Ana, Ben and Chloe. Find the one hour when all three are free and book it "
         "with the title Budget review.", lambda d: None,
         lambda d, web: web.get("booking") == [{"day": "Thursday", "time": "14:00", "title": "Budget review"}], "meeting.html"),
    Task("guests", "guests.txt in the Race folder on my desktop is a guest list. Each line has a name, whether they're coming, and their meal. The Replies folder next "
         "to it has messages from guests. Bring the list up to date and save it. If someone wrote twice, the later message counts. Add new guests at the end, "
         "written the same way. Change nothing else.", setup_guests, right_guests),
    Task("scans", "The Scans folder in the Race folder on my desktop has six scanned receipts. Rename each one after its date and shop, like "
         "2026-03-14 Harbor Cafe.png. Then make a folder called 2025 inside Scans and move the ones from 2025 into it.", setup_scans, right_scans),
]
if __name__ == "__main__":
    print(json.dumps([{"name": t.name, "say": t.say} for t in TASKS + LONGER], indent=1, ensure_ascii=False))
