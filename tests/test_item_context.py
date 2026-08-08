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
