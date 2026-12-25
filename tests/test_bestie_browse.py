"""Bestie's browsing path and its fallback to the fixed search."""

import pytest

from agents.bestie import BestieAgent
from shopper.browse.agent import BrowseResult, Source
from shopper.group_chat import GroupChat, QuotaNotice
from shopper.item_context import build_item_context
from shopper.llm import LLMClient, QuotaExceededError, get_provider
from shopper.marketplaces import MarketplaceSearchResult
from shopper.web_search import WebSearchHit, WebSearchResult


class FakeClient:
    def complete(self, *, system_prompt, user_prompt, model=None):
        if "extract shopping product names" in system_prompt.lower():
            return "Acme X1 headphones"
        return "Great pick.\nThe pages back you up."


def fake_web_search(query):
    return WebSearchResult(query=query, search_url="https://duckduckgo.com/?q=acme",
                           hits=(WebSearchHit("Fixed result", "https://fixed.example/1", "s"),))


def fake_marketplace(query):
    return MarketplaceSearchResult(marketplace="eBay", query=query,
                                   search_url="https://www.ebay.com/sch/i.html?_nkw=acme", error="mocked")


def bestie():
    return BestieAgent(slug="bestie", display_name="bestie", system_prompt="You are Bestie.")


def turn(agent, client=None):
    return agent.run_turn(client=client or FakeClient(), item=build_item_context("acme x1"), history=[],
                          marketplace_searcher=fake_marketplace, web_searcher=fake_web_search)


def test_browsed_pages_replace_the_fixed_search(monkeypatch):
    monkeypatch.setenv("SHOPPER_BROWSE", "1")
    agent = bestie()
    monkeypatch.setattr(agent.__class__, "browse_item", lambda self, **kw: BrowseResult(
        stop_reason="answered", summary="It costs $199.",
        sources=[Source("Acme X1 | Example Store", "https://shop.example/acme-x1")]))
    answer = turn(agent)
    assert answer.startswith("Great pick.\n\nPages I read:\n1. Acme X1 | Example Store — https://shop.example/acme-x1")
    assert "fixed.example" not in answer


@pytest.mark.parametrize("outcome", [
    None,  # browsing couldn't start (no Chromium)
    BrowseResult(stop_reason="step_cap"),
    BrowseResult(stop_reason="answered", summary="nothing", sources=[]),
])
def test_fixed_search_is_the_fallback(monkeypatch, outcome):
    monkeypatch.setenv("SHOPPER_BROWSE", "1")
    agent = bestie()
    monkeypatch.setattr(agent.__class__, "browse_item", lambda self, **kw: outcome)
    answer = turn(agent)
    assert "Top 3 web results:\n1. Fixed result — https://fixed.example/1" in answer


def test_browsing_off_skips_the_browser(monkeypatch):
    monkeypatch.setenv("SHOPPER_BROWSE", "0")
    agent = bestie()

    def boom(self, **kw):
        raise AssertionError("should not browse")

    monkeypatch.setattr(agent.__class__, "browse_item", boom)
    assert "Fixed result" in turn(agent)


def test_run_note_shows_as_a_shop_line_after_bestie(monkeypatch):
    monkeypatch.setenv("SHOPPER_BROWSE", "1")
    agent = bestie()

    def browse(self, **kw):
        self.notes.append("browse run X: 3 steps. Saved runs/x.json")
        return BrowseResult(stop_reason="answered", summary="ok",
                            sources=[Source("Page", "https://shop.example/p")])

    monkeypatch.setattr(agent.__class__, "browse_item", browse)
    chat = GroupChat(client=FakeClient(), agents=[agent],
                     marketplace_searcher=fake_marketplace, web_searcher=fake_web_search)
    turns = chat.respond_all(build_item_context("acme x1"))
    assert [t.speaker for t in turns] == ["bestie", "shop"]
    assert turns[1].text.startswith("browse run X")
    assert agent.notes == []


def test_quota_during_browsing_stops_the_turn(monkeypatch):
    monkeypatch.setenv("SHOPPER_BROWSE", "1")
    agent = bestie()

    def browse(self, **kw):
        raise QuotaExceededError("quota spent")

    monkeypatch.setattr(agent.__class__, "browse_item", browse)
    chat = GroupChat(client=FakeClient(), agents=[agent],
                     marketplace_searcher=fake_marketplace, web_searcher=fake_web_search)
    with pytest.raises(QuotaNotice):
        chat.respond_all(build_item_context("acme x1"))


def test_browse_item_returns_none_when_the_browser_cannot_start(monkeypatch, tmp_path):
    import shopper.browse.agent as browse_agent

    async def no_browser(*args, **kwargs):
        raise RuntimeError("Chromium missing")

    monkeypatch.setattr(browse_agent, "run_browse", no_browser)
    client = LLMClient(provider=get_provider("zai"), api_key="k" * 20, model="glm-5.3-flash",
                       base_url="https://api.z.ai/api/paas/v4")
    assert bestie().browse_item(client=client, item=build_item_context("acme"), search_query="acme") is None


def test_step_cap_comes_from_the_environment(monkeypatch):
    from agents.bestie import browse_step_cap

    monkeypatch.setenv("SHOPPER_BROWSE_STEPS", "5")
    assert browse_step_cap() == 5
    monkeypatch.setenv("SHOPPER_BROWSE_STEPS", "lots")
    assert browse_step_cap() == 8


def test_browse_item_runs_the_loop_with_the_clients_model_and_cap(monkeypatch, tmp_path):
    import shopper.browse.agent as browse_agent

    seen = {}

    async def fake_run(task, *, model, recorder, step_cap, model_settings, progress):
        progress("step 1/8: thinking")
        seen.update(task=task, model=model.model_name, cap=step_cap, settings=model_settings,
                    secrets=recorder.secrets, price=recorder.pricing.input_per_million)
        recorder.finish(messages_json=None, stop_reason="answered")
        return BrowseResult(stop_reason="answered", summary="ok", recorder=recorder)

    monkeypatch.setattr(browse_agent, "run_browse", fake_run)
    monkeypatch.setenv("SHOPPER_BROWSE_STEPS", "8")
    client = LLMClient(provider=get_provider("zai"), api_key="z" * 20, model="glm-5.3-flash",
                       base_url="https://api.z.ai/api/paas/v4", reasoning_effort="low")
    agent = bestie()
    result = agent.browse_item(client=client, item=build_item_context("acme x1"), search_query="Acme X1")
    assert result.answered
    assert seen["model"] == "glm-5.3-flash" and seen["cap"] == 8
    assert seen["settings"] == {"openai_reasoning_effort": "low"}
    assert seen["secrets"] == ("z" * 20,) and seen["price"] == 0.15
    assert "Acme X1" in seen["task"]
    assert agent.notes and agent.notes[0].startswith("browse run ")
