from shopper.marketplaces import build_ebay_search_url, parse_ebay_search_html


SAMPLE_HTML = """
<ul>
  <li class="s-item">
    <a class="s-item__link" href="https://www.ebay.com/itm/123">
      <div class="s-item__title">Used Example Headphones</div>
    </a>
    <span class="s-item__price">US $99.00</span>
    <span class="SECONDARY_INFO">Pre-Owned</span>
  </li>
  <li class="s-item">
    <a class="s-item__link" href="https://www.ebay.com/itm/456">
      <div class="s-item__title">Another Pair</div>
    </a>
    <span class="s-item__price">US $120.00</span>
    <span class="SECONDARY_INFO">Used</span>
  </li>
</ul>
"""


def test_build_ebay_search_url_encodes_query():
    url = build_ebay_search_url("Sony headphones")
    assert "_nkw=Sony+headphones" in url
    assert "LH_ItemCondition=3000" in url


def test_parse_ebay_search_html_extracts_listings():
    listings = parse_ebay_search_html(SAMPLE_HTML)
    assert len(listings) == 2
    assert listings[0].title == "Used Example Headphones"
    assert listings[0].price == "US $99.00"
    assert listings[0].condition == "Pre-Owned"
    assert listings[0].url == "https://www.ebay.com/itm/123"
