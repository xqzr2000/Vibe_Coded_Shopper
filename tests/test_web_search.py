from shopper.web_search import parse_duckduckgo_html


SAMPLE_HTML = """
<div class="result">
  <a class="result__a" href="https://example.com/review">A very good product review</a>
  <a class="result__snippet">Great battery life and comfortable fit.</a>
</div>
"""


def test_parse_public_web_search_results():
    hits = parse_duckduckgo_html(SAMPLE_HTML)
    assert len(hits) == 1
    assert hits[0].title == "A very good product review"
    assert hits[0].url == "https://example.com/review"
    assert "battery life" in hits[0].snippet
