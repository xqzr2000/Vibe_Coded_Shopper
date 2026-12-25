from __future__ import annotations

import random
from dataclasses import dataclass

from shopper.agent import ChatMessage, MarketplaceSearcher, ShopperAgent, WebSearcher
from shopper.item_context import ItemContext
from shopper.marketplaces import search_ebay
from shopper.llm import LLMClient, LLMError, QuotaExceededError
from shopper.progress import report
from shopper.web_search import search_public_web


@dataclass(frozen=True)
class AgentTurn:
    speaker: str
    text: str
    is_error: bool = False


class QuotaNotice(Exception):
    """Raised when the provider's quota is spent, so the CLI can show one notice."""


class GroupChat:
    def __init__(
        self,
        *,
        client: LLMClient,
        agents: list[ShopperAgent],
        rng: random.Random | None = None,
        marketplace_searcher: MarketplaceSearcher = search_ebay,
        web_searcher: WebSearcher = search_public_web,
    ) -> None:
        if not agents:
            raise ValueError("GroupChat requires at least one agent.")
        self.client = client
        self.agents = list(agents)
        self.rng = rng or random.Random()
        self.marketplace_searcher = marketplace_searcher
        self.web_searcher = web_searcher
        self.history: list[ChatMessage] = []

    def pick_opener(self) -> ShopperAgent:
        return self.rng.choice(self.agents)

    def respond_all(self, item: ItemContext) -> list[AgentTurn]:
        self.history.append(ChatMessage("you", item.original_input))

        order = list(self.agents)
        self.rng.shuffle(order)
        turns: list[AgentTurn] = []

        for agent in order:
            report(agent.display_name, agent.working_text)
            try:
                answer = agent.run_turn(
                    client=self.client,
                    item=item,
                    history=self.history,
                    marketplace_searcher=self.marketplace_searcher,
                    web_searcher=self.web_searcher,
                )
            except QuotaExceededError as exc:
                agent.notes.clear()
                # Every later agent would hit the same limit, so stop the turn
                # and let the user decide whether to switch providers.
                raise QuotaNotice(str(exc)) from exc
            except LLMError as exc:
                turns.extend(AgentTurn("shop", note) for note in agent.notes)
                agent.notes.clear()
                turns.append(
                    AgentTurn(
                        speaker=agent.display_name,
                        text=f"I couldn't reach the model: {exc}",
                        is_error=True,
                    )
                )
                continue

            self.history.append(ChatMessage(agent.display_name, answer))
            turns.append(AgentTurn(agent.display_name, answer))
            turns.extend(AgentTurn("shop", note) for note in agent.notes)
            agent.notes.clear()

        return turns
