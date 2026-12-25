"""Offline tests for the browser core's trimming rules and URL guard (no browser needed)."""

import socket

import pytest

from shopper.browse.core import (
    BrowserError,
    Element,
    build_snapshot,
    clean_text,
    public_url_guard,
)


def _raw(elements, text="Hello   world", url="https://shop.example/p", title="  A   page "):
    return {"url": url, "title": title, "elements": elements, "text": text}


def test_snapshot_renders_title_url_elements_and_text():
    snap = build_snapshot(
        _raw(
            [
                {"ref": 1, "role": "link", "name": "Reviews", "href": "https://shop.example/r"},
                {"ref": 2, "role": "searchbox", "name": "Search", "value": "sony", "is_search": True},
                {"ref": 3, "role": "button", "name": "Buy", "disabled": True},
            ]
        )
    )
    rendered = snap.render()
    assert rendered.splitlines()[:3] == ["Page: A page", "URL: https://shop.example/p", "Elements (3):"]
    assert '[1] link "Reviews" -> https://shop.example/r' in rendered
    assert '[2] searchbox "Search" = "sony"' in rendered
    assert '[3] button "Buy" (disabled)' in rendered
    assert rendered.endswith("Text:\nHello world")
    assert snap.approx_tokens == len(rendered) // 4


def test_snapshot_caps_elements_and_text_and_says_so():
    elements = [
        {"ref": i, "role": "link", "name": f"Item {i}", "href": f"https://shop.example/{i}"}
        for i in range(1, 101)
    ]
    snap = build_snapshot(_raw(elements, text="x" * 5000), max_elements=10, max_text_chars=100)
    assert len(snap.elements) == 10
    assert snap.total_elements == 100
    rendered = snap.render()
    assert "Elements (showing 10 of 100):" in rendered
    assert "Text (first 100 of 5000 chars):" in rendered


def test_snapshot_drops_passwords_and_repeated_links():
    snap = build_snapshot(
        _raw(
            [
                {"ref": 1, "role": "link", "name": "Home", "href": "https://shop.example/"},
                {"ref": 2, "role": "link", "name": "Home", "href": "https://shop.example/"},
                {"ref": 3, "role": "password", "name": "Password"},
                {"ref": 4, "role": "textbox", "name": ""},
            ]
        )
    )
    assert [e.ref for e in snap.elements] == [1, 4]
    assert snap.elements[1].name == "(unnamed)"
    assert "Password" not in snap.render()


def test_long_names_are_cut():
    snap = build_snapshot(_raw([{"ref": 1, "role": "button", "name": "word " * 100}]))
    assert len(snap.elements[0].name) <= 80


def test_quotes_in_names_do_not_break_the_line():
    line = Element(ref=1, role="link", name='The "best" pick').render()
    assert line == "[1] link \"The 'best' pick\""


def test_clean_text_reports_full_length():
    assert clean_text("a  b\n\n c", 3) == ("a b", 5)


@pytest.mark.parametrize("url", ["ftp://example.com/x", "file:///etc/passwd", "javascript:alert(1)", "https://"])
def test_guard_refuses_non_http_urls(url):
    with pytest.raises(BrowserError):
        public_url_guard(url)


@pytest.mark.parametrize("ip", ["127.0.0.1", "10.0.0.5", "192.168.1.2", "169.254.169.254", "::1"])
def test_guard_refuses_private_addresses(monkeypatch, ip):
    family = socket.AF_INET6 if ":" in ip else socket.AF_INET
    monkeypatch.setattr(socket, "getaddrinfo", lambda *a, **k: [(family, 0, 0, "", (ip, 0))])
    with pytest.raises(BrowserError, match="not allowed"):
        public_url_guard("https://sneaky.example/")


def test_guard_allows_public_addresses(monkeypatch):
    monkeypatch.setattr(socket, "getaddrinfo", lambda *a, **k: [(socket.AF_INET, 0, 0, "", ("93.184.215.14", 0))])
    public_url_guard("https://shop.example/product")


from shopper.browse.core import PageSnapshot, has_results  # noqa: E402


def snap(title="Acme", text="Lots of real review text " * 40, status=None, links=(), url="https://search.example/?q=x"):
    return PageSnapshot(url=url, title=title, text=text, status=status,
                        elements=[Element(ref=i + 1, role="link", name=f"r{i}", href=h) for i, h in enumerate(links)],
                        total_elements=len(links), total_text_chars=len(text))


@pytest.mark.parametrize("title,text,status,reason", [
    ("Just a moment...", "Checking your browser", None, "a Cloudflare bot check"),
    ("403 - Access Denied", "", None, "an access-denied page"),
    ("(no title)", "If this persists, please email us. Error getting results.", None, "a search error page"),
    ("Sorry", "Sorry! Page not found. The page has moved.", None, "a page-not-found error"),
    ("Review", "fine", 404, "HTTP 404"),
])
def test_blocked_pages_are_labelled(title, text, status, reason):
    s = snap(title=title, text=text, status=status)
    assert s.blocked_reason == reason
    assert "Note:" in s.render().splitlines()[2]


def test_a_real_page_mentioning_404_is_not_blocked():
    s = snap(title="RTX 5070 Ti review", text="It hit 404 fps in one esports test. " + "More text. " * 100)
    assert s.blocked_reason == ""
    assert "Note:" not in s.render()


def test_has_results_needs_links_out_and_no_block():
    links = ["https://a.example/1", "https://b.example/2", "https://c.example/3"]
    assert has_results(snap(links=links))
    assert not has_results(snap(links=links[:2]))
    assert not has_results(snap(title="Just a moment...", links=links))
    redirects = [f"https://duckduckgo.com/l/?uddg=https%3A%2F%2Fsite{i}.example" for i in range(3)]
    assert has_results(snap(links=redirects, url="https://lite.duckduckgo.com/lite/?q=x"))


def test_search_says_plainly_when_no_engine_has_results():
    import asyncio

    from shopper.browse.core import Browser, BrowserError

    browser = Browser(search_urls=("https://one.example/?q={query}", "https://two.example/?q={query}"))

    async def fake_open(url):
        if "one.example" in url:
            raise BrowserError("The page did not load")
        return snap(title="Search", text="", url=url)

    browser._open = fake_open
    with pytest.raises(BrowserError) as err:
        asyncio.run(browser.search("acme"))
    assert "No search engine returned results" in str(err.value)
    assert [x["engine"] for x in browser.last_search] == ["one.example", "two.example"]
    assert browser.last_search[1]["result"] == "no results"


def test_blank_pages_are_noticed():
    assert snap(title="Kaggle", text="").is_blank
    assert not snap(title="Kaggle", text="Overview of the competition").is_blank
    assert not snap(title="Kaggle", text="", links=["https://a.example/1"] * 3).is_blank


def test_a_blank_page_is_given_time_to_fill_in(monkeypatch):
    import asyncio

    import shopper.browse.core as core
    from shopper.browse.core import Browser

    monkeypatch.setattr(core, "SETTLE_POLL_SECONDS", 0.01)
    shots = [snap(text=""), snap(text=""), snap(text="Evaluation: accuracy")]
    browser = Browser(settle_seconds=1.0)

    async def fake_snapshot():
        return shots.pop(0) if len(shots) > 1 else shots[0]

    browser._snapshot = fake_snapshot
    assert asyncio.run(browser._settled_snapshot()).text == "Evaluation: accuracy"

    browser = Browser(settle_seconds=0.05)

    async def always_blank():
        return snap(text="")

    browser._snapshot = always_blank
    assert asyncio.run(browser._settled_snapshot()).is_blank  # gives up after settle_seconds
