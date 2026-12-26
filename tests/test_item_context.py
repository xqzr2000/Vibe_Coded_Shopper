import pytest

from shopper.item_context import ItemContextError, build_item_context, looks_like_url


def test_plain_text_becomes_item_context():
    item = build_item_context("a racing car")
    assert item.kind == "text"
    assert "a racing car" in item.context
    assert item.search_query == "a racing car"


def test_url_detection():
    assert looks_like_url("https://example.com/product/123")
    assert not looks_like_url("a racing car")
    assert not looks_like_url("ftp://example.com/file")


def test_empty_input_rejected():
    with pytest.raises(ItemContextError):
        build_item_context("   ")


def test_a_page_that_refuses_downloads_still_goes_to_the_browser(monkeypatch):
    from shopper import item_context

    def refuse(url):
        raise item_context.PageFetchError("The page returned HTTP 403.")

    monkeypatch.setattr(item_context, "fetch_public_page_context", refuse)
    monkeypatch.setenv("SHOPPER_BROWSE", "1")
    item = build_item_context("https://www.raspberrypi.com/products/raspberry-pi-5/")
    assert item.kind == "url" and item.search_query == "raspberry pi 5"
    assert "HTTP 403" in item.context and "only the browser can read it" in item.context

    monkeypatch.setenv("SHOPPER_BROWSE", "0")
    with pytest.raises(item_context.PageFetchError):
        build_item_context("https://www.raspberrypi.com/products/raspberry-pi-5/")


def test_unsafe_urls_are_still_refused_with_browsing_on(monkeypatch):
    monkeypatch.setenv("SHOPPER_BROWSE", "1")
    with pytest.raises(ItemContextError, match="Private, local, or reserved"):
        build_item_context("http://127.0.0.1/admin")


def test_query_from_url():
    from shopper.item_context import _query_from_url

    assert _query_from_url("https://www.steamdeck.com/en/tech") == "tech"
    assert _query_from_url("https://shop.example/acme_x1-pro.html") == "acme x1 pro"
    assert _query_from_url("https://shop.example/") == "shop.example"
