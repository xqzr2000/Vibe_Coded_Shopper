from agents.bestie import BestieAgent
from shopper.item_context import build_item_context
from shopper.marketplaces import MarketplaceSearchResult
from shopper.web_search import WebSearchHit, WebSearchResult


class FakeClient:
    def __init__(self):
        self.calls = []

    def complete(self, *, system_prompt, user_prompt, model=None):
        self.calls.append((system_prompt, user_prompt, model))
        if "extract shopping product names" in system_prompt.lower():
            return "Product: Sony WH-1000XM6 headphones"
        return "Excellent taste — those are slick.\nI would still compare used pairs."


def fake_web_search(query):
    assert query == "Sony WH-1000XM6 headphones"
    return WebSearchResult(
        query=query,
        search_url="https://duckduckgo.com/?q=sony",
        hits=tuple(
            WebSearchHit(
                title=f"Result {i}",
                url=f"https://example.com/{i}",
                snippet=f"Snippet {i}",
            )
            for i in range(1, 6)
        ),
    )


def fake_marketplace_search(query):
    assert query == "Sony WH-1000XM6 headphones"
    return MarketplaceSearchResult(
        marketplace="eBay",
        query=query,
        search_url="https://www.ebay.com/sch/i.html?_nkw=sony",
        error="mocked",
    )


def test_bestie_extracts_item_then_searches_and_places_three_links_after_compliment():
    agent = BestieAgent(
        slug="bestie",
        display_name="bestie",
        system_prompt="You are Bestie.",
    )
    answer = agent.run_turn(
        client=FakeClient(),
        item=build_item_context("these Sony headphones"),
        history=[],
        marketplace_searcher=fake_marketplace_search,
        web_searcher=fake_web_search,
    )

    assert answer.startswith("Excellent taste — those are slick.\n\nTop 3 web results:")
    assert "https://example.com/1" in answer
    assert "https://example.com/2" in answer
    assert "https://example.com/3" in answer
    assert "https://example.com/4" not in answer
    assert "I would still compare used pairs." in answer
