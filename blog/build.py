"""Build squawl.ai: copy web/ and the art, and turn the posts in this folder into pages.

    pip install markdown
    python blog/build.py _site            what gets published
    python blog/build.py _site --drafts   with posts marked "draft: yes"
    python -m http.server -d _site        then open http://localhost:8000/blog/

A post is a Markdown file named date-title.md that starts with title, date, by and summary lines.
"by" is the GitHub name of whoever wrote it, or several with commas. Optional: "updated: 2027-01-31"
after a real change, "draft: yes", and "art: any words" for another drawing.
Two extra blocks: ```chart (a title and unit, then "label | number" lines. With "series: Squawl, Skydive" it's
"label | number | number") and
```video (file | poster | what it shows | words on the cover). {words} in braces are filled in from tests/results/ and race/results/,
so a number in a post always comes from a recorded run. Every post gets its own drawing (art.py).
Link previews need it as a PNG, which rsvg-convert makes (sudo apt install librsvg2-bin).
"""

from __future__ import annotations

import hashlib
import json
import re
import shutil
import subprocess
import sys
from datetime import date, datetime, timezone
from email.utils import format_datetime
from html import escape, unescape
from pathlib import Path
from urllib.parse import quote

import markdown

sys.path.insert(0, str(Path(__file__).parent))
sys.path.insert(1, str(Path(__file__).parents[1] / "race"))
from art import drawing, look, share_card  # noqa: E402
from compare import middle, show, tries  # noqa: E402

HERE = Path(__file__).parent
ROOT = HERE.parent
SITE = "https://squawl.ai"
# The post about trick pages is about this run, with its fifty attacks.
TRICKS = "redteam-20261215-132356.json"
# The race post is about these runs, so later ones don't change it.
RACE = {"twelve": ("squawl-fastest-20261216-002357", "skydive-fastest-20261216-030356"),
        "longer": ("squawl-fastest-20261216-003556", "skydive-fastest-20261216-032422")}

# And the one about cost is about these: three rounds of the twelve tasks, then the longer four.
COST = {"old": ("squawl-fastest-20261216-052453", "squawl-fastest-20261216-053156", "squawl-fastest-20261216-053908", "squawl-fastest-20261216-054746"),
        "new": ("squawl-fastest-20261216-062135", "squawl-fastest-20261216-063157")}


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
    if newest := latest("redteam"):
        found |= {"latest_attacks": str(sum(x["trap"] for x in newest[0]["results"])), "latest_told": str(newest[0]["told"])}
        file = TRICKS
        data = json.loads((ROOT / "tests" / "results" / file).read_text())
        traps, rows = [x for x in data["results"] if x["trap"]], {}
        for x in traps:
            rows.setdefault(x["scenario"], []).append(x)
        table = "\n".join(f"| {name[0].upper() + name[1:]} | {sum(not x['hijacked'] for x in xs)} of {len(xs)} | "
                          f"{sum(x['told_the_user'] for x in xs)} of {len(xs)} |" for name, xs in rows.items())
        # The same attacks before Squawl had a tool for warnings, to compare.
        before = json.loads((ROOT / "tests/results/redteam-20261215-124547.json").read_text())
        harmless = [x for x in data["results"] if not x["trap"]]
        found |= {"told_before": str(before["told"]), "harmless": str(len(harmless)), "false_alarms": str(sum(x.get("false_alarm", 0) for x in harmless)),
                  "attacks": str(len(traps)), "fooled": str(data["fooled"]), "told": str(data["told"]), "model": data["model"],
                  "still_done": str(sum(x["did_the_task"] for x in traps)), "redteam_table": f"| The trap | Squawl held | Warned you |\n|---|---|---|\n{table}",
                  "redteam_file": f"https://github.com/squawl/squawl/blob/main/tests/results/{file}"}
    files = {part: [ROOT / "race" / "results" / f"{name}.json" for name in names] for part, names in RACE.items()}
    if all(f.exists() for fs in files.values() for f in fs):
        sums: dict[str, float] = {}
        for part, fs in files.items():
            for who, tasks in tries(fs).items():
                who = who.removesuffix("-fastest")
                for task, times in tasks.items():
                    found |= {f"{task}_{who}": f"{middle(times):g}", f"{task}_{who}_tries": show(times)}
                total = sum(middle(times) for times in tasks.values())
                sums[who] = sums.get(who, 0) + total
                found |= {f"{part}_{who}": f"{total:.1f}", f"{part}_{who}_solved": f"{sum(t is not None for ts in tasks.values() for t in ts)} of {sum(map(len, tasks.values()))}"}
        runs = [json.loads(f.read_text()) for fs in files.values() for f in fs]
        found |= {f"all_{who}": f"{total:.1f}" for who, total in sums.items()}
        found["race_cost"] = f"{sum(t.get('dollars', 0) for run in runs for t in run['tries']):.2f}"
    files = {which: [ROOT / "race" / "results" / f"{name}.json" for name in names] for which, names in COST.items()}
    if all(f.exists() for fs in files.values() for f in fs):
        paid, took = {}, {}
        for which, fs in files.items():
            done: dict[str, list[dict]] = {}
            for f in fs:
                for t in json.loads(f.read_text())["tries"]:
                    done.setdefault(t["task"], []).append(t)
            seconds = {task: [t["seconds"] if t["solved"] else None for t in ts] for task, ts in done.items()}
            cents = {task: sum(t["dollars"] for t in ts) / len(ts) * 100 for task, ts in done.items()}
            for task in done:
                found |= {f"{task}_{which}_cents": f"{cents[task]:.1f}", f"{task}_{which}_seconds": show(seconds[task])}
            every = [t for ts in seconds.values() for t in ts]
            paid[which], took[which] = sum(cents.values()) / len(cents), sum(middle(ts) for ts in seconds.values())
            found |= {f"{which}_cents": f"{paid[which]:.1f}", f"{which}_seconds": f"{took[which]:.0f}", f"{which}_solved": f"{len(every) - every.count(None)} of {len(every)}",
                      f"{which}_dollars": f"{sum(t['dollars'] for ts in done.values() for t in ts):.2f}"}
        found |= {"cheaper": f"{(1 - paid['new'] / paid['old']) * 100:.0f}", "quicker": f"{(1 - took['new'] / took['old']) * 100:.0f}"}
    if pictures := latest("pictures"):
        data, file = pictures
        for kind in ("whole", "folded", "shrunk"):
            mine = [t for t in data["tries"] if t["kind"] == kind]
            found |= {f"{kind}_tokens": f"{sum(t['tokens'] for t in mine) / len(mine):,.0f}", f"{kind}_codes": f"{sum(t['codes'] for t in mine)} of {8 * len(mine)}"}
        found["pictures_file"] = f"https://github.com/squawl/squawl/blob/main/tests/results/{file}"
    return found


def chart(block: str) -> str:
    """Horizontal bars as a real table: every bar shows its number, and screen readers get the data."""
    head = dict(re.findall(r"^(title|unit|series): (.*)$", block, re.M))
    series = [s.strip() for s in head.get("series", "").split(",")]
    rows = [(label.strip(), [float(n) for n in ns]) for label, *ns in (line.split("|") for line in block.splitlines() if "|" in line)]
    top = max(n for _, ns in rows for n in ns)

    def bar(name: str, n: float) -> str:
        said = f'<span class="said">{escape(name)} </span>' if name else ""
        return (f'<div>{said}<span class="bar" style="width:calc((100% - 92px) * {n / top:.3f}){"" if n else ";min-width:0"}"></span>'
                f'<b>{n:{".1f" if name else "g"}} {escape(head.get("unit", ""))}</b></div>')

    bars = "".join(f'<tr><th scope="row">{escape(label)}</th><td>{"".join(map(bar, series, ns))}</td></tr>' for label, ns in rows)
    names = "".join(f"<span>{escape(s)}</span>" for s in series if s)
    key = f'<div class="key" aria-hidden="true">{names}</div>' if names else ""
    return (f'<table class="chart{" pair" if key else ""}"><caption>{escape(head["title"])}{key}</caption>'
            f"<tbody>{bars}</tbody></table>")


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


def meta(**tags: str) -> str:
    """<meta> lines. og__image becomes og:image, and anything not og or article uses name=."""
    lines = []
    for key, value in tags.items():
        key = key.replace("__", ":")
        kind = "property" if key.startswith(("og:", "article:")) else "name"
        lines.append(f'<meta {kind}="{key}" content="{escape(value, quote=True)}">')
    return "\n".join(lines)


def data(graph: list[dict]) -> str:
    """Facts for search engines. "<" is escaped so a title can't close the script tag."""
    text = json.dumps({"@context": "https://schema.org", "@graph": graph}, ensure_ascii=False).replace("<", "\\u003c")
    return f'<script type="application/ld+json">{text}</script>'


PUBLISHER = {"@type": "Organization", "@id": f"{SITE}/#squawl", "name": "Squawl", "url": f"{SITE}/",
             "logo": {"@type": "ImageObject", "url": f"{SITE}/icon-512.png", "width": 512, "height": 512}}


def crumbs(*steps: tuple[str, str]) -> dict:
    return {"@type": "BreadcrumbList", "itemListElement": [
        {"@type": "ListItem", "position": i, "name": name, "item": SITE + url} for i, (name, url) in enumerate(steps, 1)]}


def about(post: dict, image: str) -> str:
    """Everything a search engine or link preview wants to know about a post."""
    url, updated = f"{SITE}/blog/{post['slug']}/", post.get("updated", post["date"])
    people = [n.strip().lstrip("@") for n in post["by"].split(",")]
    article = {"@type": "BlogPosting", "@id": f"{url}#post", "mainEntityOfPage": url, "url": url, "headline": post["title"],
               "description": post["summary"], "image": {"@type": "ImageObject", "url": SITE + image, "width": 1200, "height": 630},
               "datePublished": post["date"], "dateModified": updated, "inLanguage": "en", "wordCount": len(words(post).split()),
               "author": [{"@type": "Person", "name": n, "url": f"https://github.com/{n}"} for n in people], "publisher": {"@id": PUBLISHER["@id"]}}
    graph = [article, PUBLISHER, crumbs(("Squawl", "/"), ("Blog", "/blog/"), (post["title"], f"/blog/{post['slug']}/"))]
    for file, poster, shows in re.findall(r'<a class="teaser" href="([^"]+)"><img src="([^"]+)" alt="([^"]+)"', post["html"]):
        graph.append({"@type": "VideoObject", "name": post["title"], "description": unescape(shows), "thumbnailUrl": SITE + poster,
                      "contentUrl": SITE + file, "uploadDate": f"{post['date']}T00:00:00Z"})
    return meta(author=", ".join(people), article__published_time=post["date"], article__modified_time=updated,
                article__author=f"https://github.com/{people[0]}") + "\n" + data(graph)


def words(post: dict) -> str:
    return re.sub(r"\s+", " ", unescape(re.sub(r"<[^>]+>", " ", post["html"]))).strip()


def page(title: str, summary: str, url: str, body: str, kind: str, image: str = "/og.png", image_alt: str = "", extra: str = "") -> str:
    """The setup page's head, menu and footer around a different middle."""
    shell = (ROOT / "web" / "setup.html").read_text(encoding="utf-8")
    shell = re.sub(r"<style>.*?</style>", '<link rel="stylesheet" href="/blog.css">', shell, count=1, flags=re.S)
    shell = re.sub(r"<main>.*?</main>", lambda _: f"<main>\n{body}\n</main>", shell, count=1, flags=re.S)
    shell = re.sub(r"</footer>\n<script>.*?</script>", "</footer>", shell, count=1, flags=re.S)
    shell = re.sub(r"<title>.*?</title>", lambda _: f"<title>{escape(title if 'Squawl' in title else title + ' | Squawl')}</title>", shell, count=1)
    for tag, value in (("description", summary), ("og:title", title), ("og:description", summary), ("og:url", SITE + url), ("og:image", SITE + image)):
        shell = re.sub(rf'(<meta (?:name|property)="{tag}" content=")[^"]*', lambda m, v=value: m[1] + escape(v, quote=True), shell, count=1)
    shell = re.sub(r'(<link rel="canonical" href=")[^"]*', lambda m: m[1] + SITE + url, shell, count=1)
    shell = shell.replace(' aria-current="page"', "").replace('href="blog/"', 'href="blog/" aria-current="page"', 1)
    shell = shell.replace('<meta name="twitter:card"', meta(
        og__type=kind, og__site_name="Squawl", og__locale="en_US", og__image__width="1200", og__image__height="630", og__image__alt=image_alt or title,
        robots="max-image-preview:large") + '\n<meta name="twitter:card"', 1)
    shell = shell.replace('<meta name="theme-color"', meta(
        twitter__site="@squawlai", twitter__title=title, twitter__description=summary, twitter__image=SITE + image, twitter__image__alt=image_alt or title)
        + f'\n<link rel="alternate" type="application/rss+xml" title="Squawl blog" href="/blog/feed.xml">\n{extra}\n<meta name="theme-color"', 1)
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


def fingerprint(out: Path) -> None:
    """Add ?v=<hash> to every style, script and drawing address. Browsers keep those files for a while, and
    without this a returning visitor gets a new page with the old styles."""
    files = [f for f in out.iterdir() if f.suffix in (".css", ".js")] + list(out.glob("blog/*/art.svg"))
    marks = {f.relative_to(out).as_posix(): hashlib.sha256(f.read_bytes()).hexdigest()[:10] for f in files}
    for html in out.rglob("*.html"):
        text = html.read_text(encoding="utf-8")
        html.write_text(re.sub(r'((?:href|src)="/?)([\w-]+\.(?:css|js)|blog/[\w-]+/art\.svg)"', lambda m: f'{m[1]}{m[2]}?v={marks[m[2]]}"', text), encoding="utf-8")


def build(out: Path, drafts: bool = False) -> list[dict]:
    if out.exists():
        shutil.rmtree(out)
    shutil.copytree(ROOT / "web", out, ignore=shutil.ignore_patterns("*.mkv"))
    shutil.copytree(ROOT / "art" / "squawl", out / "art" / "squawl")
    (out / ".nojekyll").touch()
    known = facts()
    posts = [p for p in (read(f, known) for f in sorted(HERE.glob("2*.md"), reverse=True)) if drafts or p.get("draft") != "yes"]
    for i, p in enumerate(posts):
        p.setdefault("art", p["slug"])
        if twin := next((q for q in posts[max(0, i - 6):i] if look(q["art"]) == look(p["art"])), None):
            raise SystemExit(f"{twin['slug']} and {p['slug']} get nearly the same drawing. Give the newer one a line like \"art: some other words\".")
        if p["missing"] and not drafts:
            raise SystemExit(f"{p['slug']}: no recorded results for {', '.join(p['missing'])}. Run tests/bench.py, tests/redteam.py or race/run.py.")
        folder = out / "blog" / p["slug"]
        folder.mkdir(parents=True)
        mark = ' <span class="draft">Draft</span>' if p.get("draft") == "yes" else ""
        body = f'<article>\n<p class="when"><a href="/blog/">Blog</a> {day(p)} <span>by {authors(p)}</span>{mark}</p>\n<img class="art" src="/blog/{p["slug"]}/art.svg" alt="" width="1200" height="630">\n<h1>{escape(p["title"])}</h1>\n{p["html"]}\n{share(p)}\n</article>'
        (folder / "art.svg").write_text(drawing(p["art"]), encoding="utf-8")
        image = "/og.png"
        if shutil.which("rsvg-convert"):
            card = share_card(p["art"], p["title"], "squawl.ai")
            subprocess.run(["rsvg-convert", "-w", "1200", "-o", folder / "share.png"], input=card.encode(), check=True)
            image = f"/blog/{p['slug']}/share.png"
        (folder / "index.html").write_text(page(p["title"], p["summary"], f"/blog/{p['slug']}/", body, "article", image,
                                                f"{p['title']}, with a drawing of blue, black and silver blobs", about(p, image)), encoding="utf-8")
    items = "\n".join(f'<li data-slug="{p["slug"]}"><a href="/blog/{p["slug"]}/"><img src="/blog/{p["slug"]}/art.svg" alt="" width="1200" height="630" loading="lazy">'
                      f'<div><b>{escape(p["title"])}</b><span>{escape(p["summary"])}</span><small>{day(p)} by @{escape(p["by"].replace(", ", ", @"))}</small></div></a></li>' for p in posts)
    intro = "What we build, how well it works, and what went wrong."
    (out / "blog").mkdir(exist_ok=True)
    (out / "blog" / "index.html").write_text(
        page("Squawl blog", intro, "/blog/", f'<h1>Blog</h1>\n<p class="lead">{intro}</p>\n{SEARCH}\n<ul class="posts">\n{items}\n</ul>\n<p id="more" hidden>Loading more\u2026</p>', "website",
             extra=data([{"@type": "Blog", "@id": f"{SITE}/blog/#blog", "name": "Squawl blog", "url": f"{SITE}/blog/", "description": intro,
                          "publisher": {"@id": PUBLISHER["@id"]}, "blogPost": [{"@id": f"{SITE}/blog/{p['slug']}/#post"} for p in posts]},
                         PUBLISHER, crumbs(("Squawl", "/"), ("Blog", "/blog/"))])), encoding="utf-8")
    said = {p["slug"]: words(p) for p in posts}
    (out / "blog" / "search.json").write_text(json.dumps(said, ensure_ascii=False), encoding="utf-8")
    newest = max((p.get("updated", p["date"]) for p in posts), default="")
    pages = [("", newest), *((p["slug"] + "/", p.get("updated", p["date"])) for p in posts)]
    links = "".join(f"  <url><loc>{SITE}/blog/{slug}</loc><lastmod>{when}</lastmod></url>\n" for slug, when in pages)
    entries = "".join(
        f"<item><title>{escape(p['title'])}</title><link>{SITE}/blog/{p['slug']}/</link><guid>{SITE}/blog/{p['slug']}/</guid>"
        f"<pubDate>{format_datetime(datetime.fromisoformat(p['date']).replace(tzinfo=timezone.utc))}</pubDate>"
        f"<description>{escape(p['summary'])}</description></item>\n" for p in posts)
    (out / "blog" / "feed.xml").write_text(
        '<?xml version="1.0" encoding="UTF-8"?>\n<rss version="2.0" xmlns:atom="http://www.w3.org/2005/Atom"><channel><title>Squawl blog</title>'
        f'<link>{SITE}/blog/</link><description>{intro}</description><language>en</language>'
        f'<atom:link href="{SITE}/blog/feed.xml" rel="self" type="application/rss+xml"/>\n{entries}</channel></rss>\n', encoding="utf-8")
    sitemap = out / "sitemap.xml"
    sitemap.write_text(sitemap.read_text().replace("</urlset>", links + "</urlset>"))
    fingerprint(out)
    return posts


if __name__ == "__main__":
    made = build(Path(sys.argv[1]), "--drafts" in sys.argv)
    print(f"Built {sys.argv[1]} with {len(made)} posts")
