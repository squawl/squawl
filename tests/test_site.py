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
    assert "width:74.0%" in html and "width:18.5%" in html and "New &lt;b&gt;" in html


def test_raw_recordings_are_never_published(built):
    assert not list(built[0].rglob("*.mkv"))


def test_every_post_has_its_own_drawing_with_one_eye():
    from art import drawing
    names = [f"post {i}" for i in range(60)]
    drawings = [drawing(n) for n in names]
    assert len(set(drawings)) == 60 and drawings == [drawing(n) for n in names]  # all different, never changing
    assert all(d.count("<ellipse") == 1 for d in drawings)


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
