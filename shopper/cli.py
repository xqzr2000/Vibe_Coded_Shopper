from __future__ import annotations

import os
import random
from collections.abc import Callable

from dotenv import load_dotenv

from shopper.agent import MarketplaceSearcher, ShopperAgent, WebSearcher
from shopper.group_chat import GroupChat, QuotaNotice
from shopper.item_context import ItemContextError, build_item_context
from shopper.marketplaces import search_ebay
from shopper.llm import LLMClient, LLMError
from shopper.progress import set_reporter
from shopper.registry import AgentRegistryError, discover_agents
from shopper.web_search import search_public_web


InputFn = Callable[[str], str]
OutputFn = Callable[[str], None]
SEPARATOR = "--------"


def run_chat(
    *,
    client: LLMClient,
    input_fn: InputFn = input,
    output_fn: OutputFn = print,
    rng: random.Random | None = None,
    agents: list[ShopperAgent] | None = None,
    marketplace_searcher: MarketplaceSearcher = search_ebay,
    web_searcher: WebSearcher = search_public_web,
) -> None:
    installed_agents = agents if agents is not None else discover_agents()
    chat = GroupChat(
        client=client,
        agents=installed_agents,
        rng=rng,
        marketplace_searcher=marketplace_searcher,
        web_searcher=web_searcher,
    )
    opener = chat.pick_opener()
    # While agents work, show what they're doing ("bestie> … step 2/8: opening ...").
    set_reporter(lambda speaker, text: output_fn(f"{speaker}> … {text}"))
    try:
        _chat_loop(chat, opener, input_fn, output_fn)
    finally:
        set_reporter(None)


def _chat_loop(chat: GroupChat, opener: ShopperAgent, input_fn: InputFn, output_fn: OutputFn) -> None:

    output_fn(f"{opener.display_name}> what's popping?")
    output_fn("shop> Type an item or paste a public product URL. Type 'quit' to leave.")
    output_fn(SEPARATOR)

    while True:
        try:
            raw = input_fn("you> ").strip()
        except (EOFError, KeyboardInterrupt):
            output_fn("\nshop> later — spend wisely.")
            return

        if not raw:
            continue
        if raw.lower() in {"quit", "exit", ":q"}:
            output_fn("shop> later — spend wisely.")
            return

        try:
            item = build_item_context(raw)
            turns = chat.respond_all(item)
        except QuotaNotice as exc:
            output_fn(f"\nshop> Notice: {exc}")
            output_fn(SEPARATOR)
            continue
        except ItemContextError as exc:
            output_fn(f"\nshop> I couldn't inspect that item: {exc}")
            output_fn(SEPARATOR)
            continue
        except Exception as exc:  # keep an interactive prototype from crashing hard
            if os.getenv("SHOPPER_DEBUG") == "1":
                raise
            output_fn(f"\nshop> Something unexpected went wrong: {exc}")
            output_fn(SEPARATOR)
            continue

        output_fn("")
        for turn in turns:
            output_fn(f"{turn.speaker}> {turn.text}\n")
        output_fn(SEPARATOR)


def main() -> None:
    load_dotenv()
    try:
        client = LLMClient.from_env()
        print(f"shop> Using {client.provider.label} with {client.model}.")
        run_chat(client=client)
    except (LLMError, AgentRegistryError) as exc:
        print(f"Setup error: {exc}")
