"""Catch broken local links and anchors in the published website pages."""
from html.parser import HTMLParser
from pathlib import Path
from urllib.parse import unquote, urlsplit

import pytest


UI = Path(__file__).resolve().parents[1]
PAGES = ("index.html", "research.html", "ai-models.html")


class LinksAndIds(HTMLParser):
    def __init__(self):
        super().__init__()
        self.ids = set()
        self.urls = []

    def handle_starttag(self, tag, attrs):
        attrs = dict(attrs)
        if attrs.get("id"):
            self.ids.add(attrs["id"])
        for attr in ("href", "src"):
            if attrs.get(attr):
                self.urls.append(attrs[attr])


def parse(path: Path) -> LinksAndIds:
    parser = LinksAndIds()
    parser.feed(path.read_text(encoding="utf-8"))
    return parser


@pytest.mark.parametrize("page_name", PAGES)
def test_local_page_links_and_anchors_resolve(page_name):
    page = UI / page_name
    parsed = parse(page)
    for raw_url in parsed.urls:
        url = urlsplit(raw_url)
        if url.scheme or url.netloc or raw_url.startswith("//"):
            continue
        if not url.path:
            assert not url.fragment or url.fragment in parsed.ids, f"{page_name}: #{url.fragment}"
            continue
        target = (page.parent / unquote(url.path)).resolve()
        assert target.is_relative_to(UI.resolve()), f"{page_name}: local link escapes UI: {raw_url}"
        if target.is_dir():
            target = target / "index.html"
        assert target.is_file(), f"{page_name}: missing local target {raw_url}"
        if url.fragment and target.suffix.lower() == ".html":
            assert url.fragment in parse(target).ids, f"{page_name}: missing anchor {raw_url}"
