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
