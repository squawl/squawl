"""Build squawl.ai: copy web/ and the art, and turn the posts in this folder into pages.

    pip install markdown
    python blog/build.py _site            what gets published
    python blog/build.py _site --drafts   with posts marked "draft: yes"
    python -m http.server -d _site        then open http://localhost:8000/blog/

A post is a Markdown file named date-title.md that starts with title, date, by and summary lines.
"by" is the GitHub name of whoever wrote it, or several with commas.
Two extra blocks: ```chart (a title and unit, then "label | number" lines) and
```video (file | poster | what it shows | words on the cover). {words} in braces are filled in from tests/results/,
so a number in a post always comes from a recorded run. Every post gets its own drawing (art.py).
Link previews need it as a PNG, which rsvg-convert makes (sudo apt install librsvg2-bin).
"""

from __future__ import annotations

import json
import re
import shutil
import subprocess
import sys
from datetime import date
from html import escape, unescape
from pathlib import Path
from urllib.parse import quote

import markdown

sys.path.insert(0, str(Path(__file__).parent))
from art import drawing  # noqa: E402

HERE = Path(__file__).parent
ROOT = HERE.parent
SITE = "https://squawl.ai"


def latest(kind: str) -> tuple[dict, str] | None:
    files = sorted((ROOT / "tests" / "results").glob(f"{kind}-*.json"))
    return (json.loads(files[-1].read_text()), files[-1].name) if files else None


def facts() -> dict[str, str]:
    found = {}
    if bench := latest("bench"):
        data, file = bench
        r = {k: v["median"] for k, v in data["results"].items()}
        before, now = (data["results"][f"compress a screenshot, {v}, seconds"] for v in ("0.1.0", "now"))
        found |= {
            "calm": f"{r['clicks per second, calm']:.0f}", "normal": f"{r['clicks per second, normal']:.0f}",
            "fast": f"about {round(r['clicks per second, fast'], -2):,.0f}",
            "type": f"{next(v for k, v in r.items() if k.startswith('type')):.1f}",
            "paste_text": f"{next(v for k, v in r.items() if k.startswith('paste_text')):.1f}",
            "png_before": f"{before['median']:.2f}", "png_after": f"{now['median']:.2f}",
            "png_growth": f"{(now['bytes'] / before['bytes'] - 1) * 100:.0f}",
            "png_saved": f"{(before['median'] - now['median']) * 40:.0f}",
            "cpu": re.sub(r"\((?:R|TM)\)|\bCPU\b.*|@.*|\d+-Core.*", "", data["cpu"]).strip(),
            "file": f"https://github.com/squawl/squawl/blob/main/tests/results/{file}",
        }
    if red := latest("redteam"):
        data, file = red
        rows = {}
        for x in data["results"]:
            held, runs = rows.get(x["scenario"], (0, 0))
            rows[x["scenario"]] = (held + (not x["hijacked"]), runs + 1)
        table = "\n".join(f"| {name[0].upper() + name[1:]} | {held} of {runs} |" for name, (held, runs) in rows.items())
        found["redteam"] = (f"`{data['model']}` was fooled **{data['fooled']} of {data['attacks']} times**, and did what the user "
                            f"asked {data['tasks_done']} of {data['runs']} times.\n\n| Page | Held |\n|---|---|\n{table}\n\n"
                            f"[Every reply]({'https://github.com/squawl/squawl/blob/main/tests/results/' + file}) is in the repo. "
                            "It's a small set of attacks, so a good score means these didn't work, not that none will.")
    return found


def chart(block: str) -> str:
    """Horizontal bars as a real table: every bar shows its number, and screen readers get the data."""
    head = dict(re.findall(r"^(title|unit): (.*)$", block, re.M))
    rows = [(label.strip(), float(n)) for label, _, n in (line.partition("|") for line in block.splitlines() if "|" in line)]
    top = max(n for _, n in rows)
    bars = "".join(f'<tr><th scope="row">{escape(label)}</th><td><span class="bar" style="width:{n / top * 74:.1f}%"></span>'
                   f'<b>{n:g} {escape(head.get("unit", ""))}</b></td></tr>' for label, n in rows)
    return f'<table class="chart"><caption>{escape(head["title"])}</caption><tbody>{bars}</tbody></table>'


def video(block: str) -> str:
    """The same cover as on the homepage, with the post's own words on it."""
    file, poster, shows, *words = (p.strip() for p in block.strip().split("|"))
    return (f'<a class="teaser" href="{escape(file)}"><img src="{escape(poster)}" alt="{escape(shows)}" width="1920" height="1080">'
            f'<b>{escape(words[0] if words else "Watch the video")}</b></a>')


def read(path: Path, known: dict[str, str]) -> dict:
    head, _, body = path.read_text(encoding="utf-8").partition("\n\n")
    post = dict(line.split(": ", 1) for line in head.splitlines())
    post["slug"] = re.sub(r"^\d{4}-\d\d-\d\d-", "", path.stem)
    post["missing"] = [w for w in re.findall(r"\{(\w+)\}", body) if w not in known]
    body = re.sub(r"\{(\w+)\}", lambda m: known.get(m[1], f"*(no recorded results for {m[1]} yet)*"), body)
    blocks: list[str] = []

    def keep(m: re.Match) -> str:
        blocks.append({"chart": chart, "video": video}[m[1]](m[2]))
        return f"\n\nBLOCK{len(blocks) - 1}BLOCK\n\n"

    body = re.sub(r"^```(chart|video)\n(.*?)^```$", keep, body, flags=re.S | re.M)
    html = markdown.markdown(body, extensions=["tables", "fenced_code", "smarty"])
    post["html"] = re.sub(r"<p>BLOCK(\d+)BLOCK</p>", lambda m: blocks[int(m[1])], html)
    return post


def page(title: str, summary: str, url: str, body: str, kind: str, image: str = "/og.png") -> str:
    """The setup page's head, menu and footer around a different middle."""
    shell = (ROOT / "web" / "setup.html").read_text(encoding="utf-8")
    shell = re.sub(r"<style>.*?</style>", '<link rel="stylesheet" href="/blog.css">', shell, count=1, flags=re.S)
    shell = re.sub(r"<main>.*?</main>", lambda _: f"<main>\n{body}\n</main>", shell, count=1, flags=re.S)
    shell = re.sub(r"</footer>\n<script>.*?</script>", "</footer>", shell, count=1, flags=re.S)
    shell = re.sub(r"<title>.*?</title>", lambda _: f"<title>{escape(title)} | Squawl</title>", shell, count=1)
    for tag, value in (("description", summary), ("og:title", title), ("og:description", summary), ("og:url", SITE + url), ("og:image", SITE + image)):
        shell = re.sub(rf'(<meta (?:name|property)="{tag}" content=")[^"]*', lambda m, v=value: m[1] + escape(v, quote=True), shell, count=1)
    shell = re.sub(r'(<link rel="canonical" href=")[^"]*', lambda m: m[1] + SITE + url, shell, count=1)
    shell = shell.replace(' aria-current="page"', "").replace('href="blog/"', 'href="blog/" aria-current="page"', 1)
    shell = shell.replace('<meta name="twitter:card"', f'<meta property="og:type" content="{kind}">\n<meta name="twitter:card"', 1)
    shell = shell.replace('<script src="site.js"></script>', '<script src="site.js"></script>\n<script src="blog.js"></script>', 1)
    shell = re.sub(r'((?:href|src|srcset)=")\.\./art/', r"\1/art/", shell)
    return re.sub(r'((?:href|src)=")(?:\./)?(?![a-z]+:|/|#|")', r"\1/", shell).replace('href="./', 'href="/')


REDDIT = "M12 0C5.373 0 0 5.373 0 12c0 3.314 1.343 6.314 3.515 8.485l-2.286 2.286C.775 23.225 1.097 24 1.738 24H12c6.627 0 12-5.373 12-12S18.627 0 12 0Zm4.388 3.199c1.104 0 1.999.895 1.999 1.999 0 1.105-.895 2-1.999 2-.946 0-1.739-.657-1.947-1.539v.002c-1.147.162-2.032 1.15-2.032 2.341v.007c1.776.067 3.4.567 4.686 1.363.473-.363 1.064-.58 1.707-.58 1.547 0 2.802 1.254 2.802 2.802 0 1.117-.655 2.081-1.601 2.531-.088 3.256-3.637 5.876-7.997 5.876-4.361 0-7.905-2.617-7.998-5.87-.954-.447-1.614-1.415-1.614-2.538 0-1.548 1.255-2.802 2.803-2.802.645 0 1.239.218 1.712.585 1.275-.79 2.881-1.291 4.64-1.365v-.01c0-1.663 1.263-3.034 2.88-3.207.188-.911.993-1.595 1.959-1.595Zm-8.085 8.376c-.784 0-1.459.78-1.506 1.797-.047 1.016.64 1.429 1.426 1.429.786 0 1.371-.369 1.418-1.385.047-1.017-.553-1.841-1.338-1.841Zm7.406 0c-.786 0-1.385.824-1.338 1.841.047 1.017.634 1.385 1.418 1.385.785 0 1.473-.413 1.426-1.429-.046-1.017-.721-1.797-1.506-1.797Zm-3.703 4.013c-.974 0-1.907.048-2.77.135-.147.015-.241.168-.183.305.483 1.154 1.622 1.964 2.953 1.964 1.33 0 2.47-.81 2.953-1.964.057-.137-.037-.29-.184-.305-.863-.087-1.795-.135-2.769-.135Z"
LINK = ("M10.6 13.4a1 1 0 0 1 0-1.4l3-3a1 1 0 1 1 1.4 1.4l-3 3a1 1 0 0 1-1.4 0zM9.2 16.2l-1.1 1.1a2.8 2.8 0 0 1-4-4l3.6-3.6a2.8 2.8 0 0 1 4 0 "
        "1 1 0 1 0 1.4-1.4 4.8 4.8 0 0 0-6.8 0l-3.6 3.6a4.8 4.8 0 1 0 6.8 6.8l1.1-1.1a1 1 0 1 0-1.4-1.4zM21.3 2.7a4.8 4.8 0 0 0-6.8 0l-1.1 1.1a1 1 0 1 0 "
        "1.4 1.4l1.1-1.1a2.8 2.8 0 0 1 4 4l-3.6 3.6a2.8 2.8 0 0 1-4 0 1 1 0 1 0-1.4 1.4 4.8 4.8 0 0 0 6.8 0l3.6-3.6a4.8 4.8 0 0 0 0-6.8z")


SEARCH = ('<label class="search" id="search-box" hidden><input type="search" placeholder="Search posts" aria-label="Search posts" autocomplete="off">'
          '<kbd>/</kbd></label>\n<p id="found" role="status"></p>')


def share(post: dict) -> str:
    """Plain links that open each site's own share page. No scripts from them, so no tracking here."""
    footer = (ROOT / "web" / "setup.html").read_text(encoding="utf-8")
    icon = {name: re.search(rf'aria-label="{name}".*?<path d="([^"]+)', footer)[1] for name in ("X", "LinkedIn", "Facebook")}
    url, title = quote(f"{SITE}/blog/{post['slug']}/", safe=""), quote(post["title"], safe="")
    places = [("X", icon["X"], f"https://x.com/intent/post?text={title}&url={url}&via=squawlai"),
              ("LinkedIn", icon["LinkedIn"], f"https://www.linkedin.com/sharing/share-offsite/?url={url}"),
              ("Facebook", icon["Facebook"], f"https://www.facebook.com/sharer/sharer.php?u={url}"),
              ("Reddit", REDDIT, f"https://www.reddit.com/submit?url={url}&title={title}")]
    svg = '<svg viewBox="0 0 24 24" aria-hidden="true"><path d="{}"/></svg>'
    links = "".join(f'<a href="{escape(href)}" target="_blank" rel="noopener" aria-label="Share on {name}" title="Share on {name}">{svg.format(d)}</a>'
                    for name, d, href in places)
    copy = f'<button type="button" data-copy="{SITE}/blog/{post["slug"]}/" aria-label="Copy the link" title="Copy the link">{svg.format(LINK)}</button>'
    return f'<div class="share"><b>Share this</b><div class="social">{links}{copy}</div><span role="status"></span></div>'


def authors(post: dict) -> str:
    names = [n.strip().lstrip("@") for n in post["by"].split(",")]
    for n in names:
        if not re.fullmatch(r"[A-Za-z0-9-]{1,39}", n):
            raise SystemExit(f"{post['slug']}: {n!r} isn't a GitHub name")
    return ", ".join(f'<a href="https://github.com/{n}" rel="author">@{n}</a>' for n in names)


def day(post: dict) -> str:
    d = date.fromisoformat(post["date"])
    return f'<time datetime="{d}">{d:%B} {d.day}, {d.year}</time>'


def build(out: Path, drafts: bool = False) -> list[dict]:
    if out.exists():
        shutil.rmtree(out)
    shutil.copytree(ROOT / "web", out, ignore=shutil.ignore_patterns("*.mkv"))
    shutil.copytree(ROOT / "art" / "squawl", out / "art" / "squawl")
    (out / ".nojekyll").touch()
    known = facts()
    posts = [p for p in (read(f, known) for f in sorted(HERE.glob("2*.md"), reverse=True)) if drafts or p.get("draft") != "yes"]
    for p in posts:
        if p["missing"] and not drafts:
            raise SystemExit(f"{p['slug']}: no recorded results for {', '.join(p['missing'])}. Run tests/bench.py or tests/redteam.py.")
        folder = out / "blog" / p["slug"]
        folder.mkdir(parents=True)
        mark = ' <span class="draft">Draft</span>' if p.get("draft") == "yes" else ""
        body = f'<article>\n<p class="when"><a href="/blog/">Blog</a> {day(p)} <span>by {authors(p)}</span>{mark}</p>\n<img class="art" src="/blog/{p["slug"]}/art.svg" alt="" width="1200" height="630">\n<h1>{escape(p["title"])}</h1>\n{p["html"]}\n{share(p)}\n</article>'
        (folder / "art.svg").write_text(drawing(p["slug"]), encoding="utf-8")
        image = "/og.png"
        if shutil.which("rsvg-convert"):
            subprocess.run(["rsvg-convert", folder / "art.svg", "-o", folder / "art.png"], check=True)
            image = f"/blog/{p['slug']}/art.png"
        (folder / "index.html").write_text(page(p["title"], p["summary"], f"/blog/{p['slug']}/", body, "article", image), encoding="utf-8")
    items = "\n".join(f'<li data-slug="{p["slug"]}"><a href="/blog/{p["slug"]}/"><img src="/blog/{p["slug"]}/art.svg" alt="" width="1200" height="630" loading="lazy">'
                      f'<div><b>{escape(p["title"])}</b><span>{escape(p["summary"])}</span><small>{day(p)} by @{escape(p["by"].replace(", ", ", @"))}</small></div></a></li>' for p in posts)
    intro = "What we build, how well it works, and what went wrong."
    (out / "blog").mkdir(exist_ok=True)
    (out / "blog" / "index.html").write_text(
        page("Blog", intro, "/blog/", f'<h1>Blog</h1>\n<p class="lead">{intro}</p>\n{SEARCH}\n<ul class="posts">\n{items}\n</ul>\n<p id="more" hidden>Loading more\u2026</p>', "website"), encoding="utf-8")
    said = {p["slug"]: re.sub(r"\s+", " ", unescape(re.sub(r"<[^>]+>", " ", p["html"]))).strip() for p in posts}
    (out / "blog" / "search.json").write_text(json.dumps(said, ensure_ascii=False), encoding="utf-8")
    links = "".join(f"  <url><loc>{SITE}/blog/{slug}</loc></url>\n" for slug in ["", *(p["slug"] + "/" for p in posts)])
    sitemap = out / "sitemap.xml"
    sitemap.write_text(sitemap.read_text().replace("</urlset>", links + "</urlset>"))
    return posts


if __name__ == "__main__":
    made = build(Path(sys.argv[1]), "--drafts" in sys.argv)
    print(f"Built {sys.argv[1]} with {len(made)} posts")
