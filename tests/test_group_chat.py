import random

from agents.bestie import AGENT as BESTIE
from agents.mom import AGENT as MOM
from shopper.group_chat import GroupChat
from shopper.item_context import build_item_context
from shopper.marketplaces import MarketplaceListing, MarketplaceSearchResult
from shopper.web_search import WebSearchHit, WebSearchResult


class FakeOpenRouterClient:
    def __init__(self):
        self.calls = []

    def complete(self, *, system_prompt, user_prompt, model=None):
        self.calls.append((system_prompt, user_prompt, model))
        if "extract shopping product names" in system_prompt.lower():
            return "racing car"
        if "You are Bestie" in system_prompt:
            return "That is a ridiculously fun pick.\nI can see why it caught your eye."
        return "I know it's tempting, but keep the money for now."


def fake_marketplace_search(query):
    return MarketplaceSearchResult(
        marketplace="eBay",
        query=query,
        search_url="https://www.ebay.com/sch/i.html?_nkw=test",
        listings=(
            MarketplaceListing(
                title="Used racing car model",
                price="$50",
                condition="Pre-Owned",
                url="https://www.ebay.com/itm/123",
            ),
        ),
    )


def fake_web_search(query):
    return WebSearchResult(
        query=f"{query} review best features",
        search_url="https://duckduckgo.com/?q=test",
        hits=(
            WebSearchHit(
                title="Racing car review",
                url="https://example.com/review",
                snippet="Fast and fun on a closed track.",
            ),
            WebSearchHit(
                title="Racing car buyer guide",
                url="https://example.com/guide",
                snippet="What to know before buying.",
            ),
            WebSearchHit(
                title="Racing car comparison",
                url="https://example.com/compare",
                snippet="Comparison with alternatives.",
            ),
            WebSearchHit(
                title="Fourth result",
                url="https://example.com/fourth",
                snippet="Should be trimmed.",
            ),
        ),
    )


def test_every_agent_responds_and_later_agent_sees_group_history():
    client = FakeOpenRouterClient()
    chat = GroupChat(
        client=client,
        agents=[MOM, BESTIE],
        rng=random.Random(4),
        marketplace_searcher=fake_marketplace_search,
        web_searcher=fake_web_search,
    )

    turns = chat.respond_all(build_item_context("a racing car"))

    assert {turn.speaker for turn in turns} == {"mom", "bestie"}
    # Bestie uses one OpenRouter call to extract the product and one to talk;
    # Mom uses one call to talk.
    assert len(client.calls) == 3

    extraction_calls = [
        call for call in client.calls if "extract shopping product names" in call[0].lower()
    ]
    assert len(extraction_calls) == 1

    bestie_calls = [call for call in client.calls if "You are Bestie" in call[0]]
    assert len(bestie_calls) == 1
    assert "Used racing car model" in bestie_calls[0][1]
    assert "Racing car review" in bestie_calls[0][1]

    bestie_turn = next(turn for turn in turns if turn.speaker == "bestie")
    assert bestie_turn.text.startswith("That is a ridiculously fun pick.")
    assert "Top 3 web results:" in bestie_turn.text
    assert "https://example.com/review" in bestie_turn.text
    assert "https://example.com/guide" in bestie_turn.text
    assert "https://example.com/compare" in bestie_turn.text
    assert "https://example.com/fourth" not in bestie_turn.text
    assert bestie_turn.text.index("Top 3 web results:") > bestie_turn.text.index(
        "That is a ridiculously fun pick."
    )

    # Random(4) makes Bestie speak first, so Mom's prompt should include the
    # complete Bestie message from the shared transcript.
    mom_call = next(call for call in client.calls if "You are Mom" in call[0])
    assert f"bestie> {bestie_turn.text}" in mom_call[1]
