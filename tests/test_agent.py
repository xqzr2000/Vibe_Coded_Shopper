from shopper.agent import ShopperAgent, clean_agent_reply
from shopper.item_context import build_item_context


class SafetyThenReplyClient:
    def __init__(self):
        self.calls = 0

    def complete(self, *, system_prompt, user_prompt, model=None):
        self.calls += 1
        if self.calls == 1:
            return "Safety Check: safe\nActual useful reply."
        return "should not be called"


class SafetyOnlyThenReplyClient:
    def __init__(self):
        self.calls = 0

    def complete(self, *, system_prompt, user_prompt, model=None):
        self.calls += 1
        if self.calls == 1:
            return "**Safety Check: safe**"
        return "Actual in-character reply."


def test_clean_agent_reply_removes_safety_check_line():
    assert clean_agent_reply("Safety Check: safe\nHello") == "Hello"
    assert clean_agent_reply("**Safety Check: safe**\nHello") == "Hello"


def test_agent_never_surfaces_safety_check_boilerplate():
    agent = ShopperAgent("test", "test", "You are Test.")
    answer = agent.respond(
        client=SafetyThenReplyClient(),
        item=build_item_context("headphones"),
        history=[],
    )
    assert answer == "Actual useful reply."


def test_agent_retries_if_reply_is_only_safety_boilerplate():
    client = SafetyOnlyThenReplyClient()
    agent = ShopperAgent("test", "test", "You are Test.")
    answer = agent.respond(
        client=client,
        item=build_item_context("headphones"),
        history=[],
    )
    assert answer == "Actual in-character reply."
    assert client.calls == 2
