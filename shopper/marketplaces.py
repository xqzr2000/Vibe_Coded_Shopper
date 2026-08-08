from __future__ import annotations

from dataclasses import dataclass
from urllib.parse import quote_plus

import requests
from bs4 import BeautifulSoup


EBAY_SEARCH_BASE = "https://www.ebay.com/sch/i.html"
EBAY_USER_AGENT = (
    "Mozilla/5.0 (X11; Linux x86_64) AppleWebKit/537.36 "
    "(KHTML, like Gecko) Chrome/124.0 Safari/537.36 ShopperAgent/0.2"
)


@dataclass(frozen=True)
class MarketplaceListing:
    title: str
    price: str
    condition: str
    url: str


@dataclass(frozen=True)
class MarketplaceSearchResult:
    marketplace: str
    query: str
    search_url: str
    listings: tuple[MarketplaceListing, ...] = ()
    error: str = ""


def build_ebay_search_url(query: str) -> str:
    # _sop=15 asks eBay for price + shipping, lowest first. eBay may still
    # personalize/rewrite result ordering, so agents must treat it as best-effort.
    return f"{EBAY_SEARCH_BASE}?_nkw={quote_plus(query)}&_sop=15&LH_ItemCondition=3000"


def parse_ebay_search_html(html: str, *, max_results: int = 5) -> tuple[MarketplaceListing, ...]:
    soup = BeautifulSoup(html, "html.parser")
    found: list[MarketplaceListing] = []
    seen_urls: set[str] = set()

    for card in soup.select("li.s-item"):
        title_node = card.select_one(".s-item__title")
        link_node = card.select_one("a.s-item__link")
        if not title_node or not link_node:
            continue

        title = " ".join(title_node.stripped_strings).strip()
        url = str(link_node.get("href") or "").strip()
        if not title or not url or url in seen_urls or title.lower() == "shop on ebay":
            continue

        price_node = card.select_one(".s-item__price")
        condition_node = card.select_one(".SECONDARY_INFO")
        price = " ".join(price_node.stripped_strings).strip() if price_node else "price not shown"
        condition = (
            " ".join(condition_node.stripped_strings).strip()
            if condition_node
            else "condition not shown"
        )

        found.append(MarketplaceListing(title, price, condition, url))
        seen_urls.add(url)
        if len(found) >= max_results:
            break

    return tuple(found)


def search_ebay(query: str, *, max_results: int = 5, timeout_seconds: int = 15) -> MarketplaceSearchResult:
    query = " ".join(query.split()).strip()[:180]
    search_url = build_ebay_search_url(query)
    if not query:
        return MarketplaceSearchResult(
            marketplace="eBay",
            query=query,
            search_url=search_url,
            error="No usable item name was available for marketplace search.",
        )

    try:
        response = requests.get(
            search_url,
            headers={"User-Agent": EBAY_USER_AGENT, "Accept-Language": "en-US,en;q=0.9"},
            timeout=timeout_seconds,
        )
    except requests.RequestException as exc:
        return MarketplaceSearchResult(
            marketplace="eBay",
            query=query,
            search_url=search_url,
            error=f"Could not reach eBay: {exc}",
        )

    if not response.ok:
        return MarketplaceSearchResult(
            marketplace="eBay",
            query=query,
            search_url=search_url,
            error=f"eBay returned HTTP {response.status_code}.",
        )

    listings = parse_ebay_search_html(response.text, max_results=max_results)
    if not listings:
        return MarketplaceSearchResult(
            marketplace="eBay",
            query=query,
            search_url=search_url,
            error="No listing cards could be extracted from the public search page.",
        )

    return MarketplaceSearchResult(
        marketplace="eBay",
        query=query,
        search_url=search_url,
        listings=listings,
    )


def format_marketplace_context(result: MarketplaceSearchResult) -> str:
    lines = [
        f"Marketplace: {result.marketplace}",
        f"Search query: {result.query}",
        f"Search URL: {result.search_url}",
        "These are best-effort public search results. Verify price, shipping, condition, seller, and availability before relying on them.",
    ]
    if result.error:
        lines.append(f"Search status: {result.error}")
    if result.listings:
        lines.append("Listings:")
        for index, listing in enumerate(result.listings, start=1):
            lines.append(
                f"{index}. {listing.title} | {listing.price} | {listing.condition} | {listing.url}"
            )
    return "\n".join(lines)
