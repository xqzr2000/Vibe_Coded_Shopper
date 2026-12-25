import random

from agents.bestie import AGENT as BESTIE
from agents.mom import AGENT as MOM
from shopper.cli import SEPARATOR, run_chat
from shopper.marketplaces import MarketplaceSearchResult
from shopper.web_search import WebSearchHit, WebSearchResult


class FakeLLMClient:
    def complete(self, *, system_prompt, user_prompt, model=None):
        if "extract shopping product names" in system_prompt.lower():
            return "racing car"
        if "You are Bestie" in system_prompt:
            return "Love that pick.\nBestie answer."
        return "mom answer"


def no_network_marketplace_search(query):
    return MarketplaceSearchResult(
        marketplace="eBay",
        query=query,
        search_url="https://www.ebay.com/sch/i.html?_nkw=test",
        error="mocked offline search",
    )


def fake_web_search(query):
    return WebSearchResult(
        query=query,
        search_url="https://duckduckgo.com/?q=test",
        hits=(
            WebSearchHit("One", "https://example.com/1", "one"),
            WebSearchHit("Two", "https://example.com/2", "two"),
            WebSearchHit("Three", "https://example.com/3", "three"),
        ),
    )


def test_terminal_chat_opens_and_both_agents_talk_with_separators():
    entries = iter(["a racing car", "quit"])
    output = []

    run_chat(
        client=FakeLLMClient(),
        input_fn=lambda prompt: next(entries),
        output_fn=output.append,
        rng=random.Random(1),
        agents=[MOM, BESTIE],
        marketplace_searcher=no_network_marketplace_search,
        web_searcher=fake_web_search,
    )

    transcript = "\n".join(output)
    assert "what's popping?" in transcript
    assert "mom> mom answer" in transcript
    assert "bestie> Love that pick." in transcript
    assert "Top 3 web results:" in transcript
    assert "later — spend wisely" in transcript
    assert output.count(SEPARATOR) == 2


class QuotaSpentClient:
    def __init__(self):
        self.calls = 0

    def complete(self, *, system_prompt, user_prompt, model=None):
        from shopper.llm import QuotaExceededError

        self.calls += 1
        raise QuotaExceededError("FreeInference's daily quota is used up.")


def test_quota_spent_shows_one_notice_and_keeps_the_chat_open():
    entries = iter(["a racing car", "quit"])
    output = []
    client = QuotaSpentClient()

    run_chat(
        client=client,
        input_fn=lambda prompt: next(entries),
        output_fn=output.append,
        rng=random.Random(1),
        agents=[MOM, BESTIE],
        marketplace_searcher=no_network_marketplace_search,
        web_searcher=fake_web_search,
    )

    transcript = "\n".join(output)
    assert transcript.count("shop> Notice:") == 1
    assert "daily quota is used up" in transcript
    assert "later — spend wisely" in transcript
    # The first agent hits the limit, and the turn stops there.
    assert client.calls == 1
