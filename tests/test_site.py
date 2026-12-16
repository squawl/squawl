"""The website builds, its links work, and posts only use recorded numbers."""

import re
import sys
from pathlib import Path

import pytest

pytest.importorskip("markdown")
sys.path.insert(0, str(Path(__file__).parents[1] / "blog"))
import build as site  # noqa: E402


@pytest.fixture(scope="module")
def built(tmp_path_factory):
    out = tmp_path_factory.mktemp("site") / "_site"
    return out, site.build(out)


def test_every_local_link_and_image_exists(built):
    out, _ = built
    missing = []
    for page in out.rglob("*.html"):
        html = re.sub(r"<script.*?</script>", "", page.read_text(), flags=re.S)
        for link in re.findall(r'(?:href|src|srcset|poster)="([^"#]+)', html):
            if re.match(r"[a-z]+:", link):
                continue
            link = link.split("?")[0]
            # The oldest pages use ../art/, which browsers resolve to /art/ at the top of the site.
            target = out / link.lstrip("/") if link.startswith("/") else out / link[3:] if link.startswith("../") else page.parent / link
            if not (target / "index.html" if target.is_dir() else target).exists():
                missing.append(f"{page.relative_to(out)}: {link}")
    assert not missing


def test_drafts_stay_private(built, tmp_path):
    out, posts = built
    assert not any(p.get("draft") == "yes" for p in posts)
    drafts = site.build(tmp_path / "_site", drafts=True)
    assert len(drafts) >= len(posts)


def test_charts_show_every_number_and_scale_to_the_largest():
    html = site.chart("title: T\nunit: s\nOld | 10\nNew <b> | 2.5")
    assert html.count('class="bar"') == 2 and "10 s" in html and "2.5 s" in html
    assert "* 1.000)" in html and "* 0.250)" in html and "New &lt;b&gt;" in html


def test_a_chart_can_compare_two():
    html = site.chart("title: T\nunit: s\nseries: Squawl, Other\nTask | 4 | 8.5")
    assert html.count('class="bar"') == 2 and "4.0 s" in html and "8.5 s" in html and "* 0.471)" in html
    assert '<span class="said">Squawl </span>' in html and '<span class="said">Other </span>' in html


def test_raw_recordings_are_never_published(built):
    assert not list(built[0].rglob("*.mkv"))


def test_every_post_has_its_own_drawing_with_one_eye():
    from art import drawing
    names = [f"post {i}" for i in range(60)]
    drawings = [drawing(n) for n in names]
    assert len(set(drawings)) == 60 and drawings == [drawing(n) for n in names]  # all different, never changing
    assert all(d.count("<ellipse") == 1 for d in drawings)


def test_two_posts_in_a_row_cannot_look_alike(built, tmp_path, monkeypatch):
    from art import look
    looks = [look(p["art"]) for p in built[1]]
    assert len(set(looks[:6])) == len(looks[:6])
    for name in ("2026-01-01-one", "2026-01-02-two"):
        (tmp_path / f"{name}.md").write_text(f"title: T\ndate: {name[:10]}\nby: a\nsummary: S\nart: same\n\nHello")
    monkeypatch.setattr(site, "HERE", tmp_path)
    with pytest.raises(SystemExit, match="two and one get nearly the same drawing"):
        site.build(tmp_path / "_site")


def test_posts_name_their_author_and_can_be_shared(built):
    out, posts = built
    for p in posts:
        html = (out / "blog" / p["slug"] / "index.html").read_text()
        assert f'href="https://github.com/{p["by"].split(",")[0]}" rel="author">@' in html
        link = f"https%3A%2F%2Fsquawl.ai%2Fblog%2F{p['slug']}%2F"
        assert html.count(link) == 4  # X, LinkedIn, Facebook, Reddit
        assert f'data-copy="https://squawl.ai/blog/{p["slug"]}/"' in html


def test_an_author_must_be_a_github_name():
    with pytest.raises(SystemExit):
        site.authors({"slug": "x", "by": 'someone"><script>'})


def test_every_post_is_listed_and_searchable_without_scripts(built):
    import json

    out, posts = built
    html = (out / "blog" / "index.html").read_text()
    words = json.loads((out / "blog" / "search.json").read_text())
    for p in posts:
        assert f'<li data-slug="{p["slug"]}">' in html
        assert len(words[p["slug"]]) > 200 and "<" not in words[p["slug"]]
    assert "<li hidden" not in html


def test_videos_get_a_cover_with_their_own_words(built):
    html = site.video("/a.mp4 | /a.jpg | A cat | Meet the <cat>")
    assert 'href="/a.mp4"' in html and 'alt="A cat"' in html and "<b>Meet the &lt;cat&gt;</b>" in html
    assert "<b>Watch the video</b>" in site.video("/a.mp4 | /a.jpg | A cat")
    for page in built[0].rglob("*.html"):  # no bare players: they all go through the cover
        assert "<video" not in re.sub(r"<script.*?</script>", "", page.read_text(), flags=re.S)


def test_changed_styles_get_a_new_address(built, tmp_path):
    out, _ = built
    for page in out.rglob("*.html"):
        files = re.findall(r'(?:href|src)="(/?[\w-]+\.(?:css|js)[^"]*)"', page.read_text())
        assert files and all(re.search(r"\?v=[0-9a-f]{10}$", f) for f in files), page

    (tmp_path / "a.css").write_text("one")
    page = tmp_path / "p.html"
    page.write_text('<link href="/a.css">')
    site.fingerprint(tmp_path)
    before = page.read_text()
    (tmp_path / "a.css").write_text("two")
    page.write_text('<link href="/a.css">')
    site.fingerprint(tmp_path)
    assert page.read_text() != before


def tags(html):
    return dict(re.findall(r'<meta (?:name|property)="([^"]+)" content="([^"]*)"', html))


def test_posts_tell_search_engines_and_link_previews_everything(built):
    import json

    from PIL import Image

    out, posts = built
    titles, summaries = set(), set()
    for p in posts:
        html = (out / "blog" / p["slug"] / "index.html").read_text()
        head = html[:html.index("</head>")]
        t, url = tags(head), f"https://squawl.ai/blog/{p['slug']}/"
        title = re.search(r"<title>(.*?)</title>", head)[1]
        titles.add(title)
        summaries.add(t["description"])
        assert len(title) <= 60 and 50 <= len(t["description"]) <= 160, (title, len(t["description"]))
        assert f'<link rel="canonical" href="{url}">' in head and t["og:url"] == url and t["og:type"] == "article"
        assert html.count("<h1>") == 1 and 'rel="alternate" type="application/rss+xml"' in head
        assert t["twitter:card"] == "summary_large_image" and t["og:title"] == t["twitter:title"] and t["og:image:alt"]
        assert t["article:published_time"] == p["date"] and t["og:image"] == t["twitter:image"]
        assert len(re.findall(r'(?:name|property)="([^"]+)"', head)) == len(set(re.findall(r'(?:name|property)="([^"]+)"', head)))
        picture = out / t["og:image"].removeprefix("https://squawl.ai/")
        assert Image.open(picture).size == (1200, 630) and picture.stat().st_size < 1_000_000
        facts = {g["@type"]: g for g in json.loads(re.search(r'<script type="application/ld\+json">(.*?)</script>', head)[1])["@graph"]}
        post = facts["BlogPosting"]
        assert post["headline"] == p["title"] and post["datePublished"] == p["date"] and post["author"][0]["url"].startswith("https://github.com/")
        assert len(facts["BreadcrumbList"]["itemListElement"]) == 3
        assert ("VideoObject" in facts) == ('class="teaser"' in html)
    assert len(titles) == len(summaries) == len(posts)  # no two posts compete with each other


def test_feed_and_sitemap_list_the_posts(built):
    from xml.etree import ElementTree

    out, posts = built
    feed = ElementTree.parse(out / "blog" / "feed.xml").getroot()
    assert [i.findtext("title") for i in feed.iter("item")] == [p["title"] for p in posts]
    sitemap = (out / "sitemap.xml").read_text()
    ElementTree.fromstring(sitemap)
    assert all(f"/blog/{p['slug']}/</loc><lastmod>{p['date']}" in sitemap for p in posts)


def test_a_title_cannot_break_out_of_the_page_data():
    assert "</script><script>" not in site.data([{"name": "</script><script>alert(1)"}])


def test_scenes_are_up_to_date_and_squawl_is_alone_with_its_eye():
    sys.path.insert(0, str(Path(__file__).parents[1] / "art"))
    from scenes import scenes

    for name, drawing in scenes().items():
        assert (Path(__file__).parents[1] / "web" / "scenes" / f"{name}.svg").read_text() == drawing, f"run art/scenes.py ({name})"
        assert drawing.count("<ellipse") <= 1 and "prefers-reduced-motion" in drawing
