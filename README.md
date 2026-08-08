# Shopper Agent

A terminal-first, OpenRouter-backed **multi-agent shopping group chat**, inspired by OpenClaw's modular agent approach.

Instead of one shopping assistant, the repo now has a room full of personalities. Each personality lives in its own Python file and can independently talk through OpenRouter.

## Current agents

### Mom — `agents/mom.py`

Mom's mission is simple: **try to convince you not to spend the money.**

She looks for practical reasons to skip or delay the purchase: duplication, maintenance, storage, subscriptions, depreciation, likely usage, opportunity cost, and simpler ways to solve the same need.

### Bestie — `agents/bestie.py`

Bestie takes the opposite side. Bestie:

- compliments your taste;
- uses OpenRouter to extract/normalize the concrete shopping item from text or fetched page context;
- searches DuckDuckGo's non-JavaScript HTML results for that normalized item;
- prints the **top 3 real search-result links immediately after the compliment**;
- points out what is genuinely appealing about the item using the retrieved context;
- performs a best-effort public eBay search for used options;
- surfaces promising second-hand alternatives;
- never calls something cheaper unless the available price context supports the comparison.

Bestie's product extraction and search orchestration live directly in `agents/bestie.py` (`extract_shopping_item`, `search_item`, and `format_search_links`) so future specialized agents can own different tools without bloating `shop.py`.

If public search or eBay blocks the request or changes its HTML, the chat keeps working and Bestie receives the search URL plus a clear failure note instead of fabricated results.

## Start the group chat

```bash
python shop.py
```

A random installed agent opens the room:

```text
mom> what's popping?
shop> Type an item or paste a public product URL. Type 'quit' to leave.
--------
you> Sony WH-1000XM6

bestie> Great pick — those are seriously nice headphones.

Top 3 web results:
1. ... — https://...
2. ... — https://...
3. ... — https://...

...

mom> ...

--------
```

or perhaps:

```text
bestie> what's popping?
```

For each valid shopping message, **every installed agent gets a turn**. The agents are called sequentially, so later speakers can see and react to earlier speakers in the same group-chat transcript. The terminal prints `--------` after each shopping round so separate purchase conversations are easy to scan.

You can type a description:

```text
a racing car
```

or paste a public product/page URL. URLs are fetched by the app, reduced to bounded page context, then supplied to the agents as untrusted data.

## Codespaces quick start

1. Push this repository to GitHub.
2. Open **Code → Codespaces → Create codespace on main**.
3. Create an OpenRouter API key.
4. In the Codespace terminal:

```bash
cp .env.example .env
```

5. Put your key in `.env`:

```text
OPENROUTER_API_KEY=sk-or-v1-...
OPENROUTER_MODEL=openrouter/free
```

6. Start the room:

```bash
python shop.py
```

The dev container installs the dependencies automatically.

## OpenRouter

The shared default is:

```text
OPENROUTER_MODEL=openrouter/free
```

Every agent uses that model unless you give it an agent-specific override. Bestie normally makes two model calls per shopping turn (one extraction call plus one conversational reply):

```text
OPENROUTER_MODEL_MOM=openrouter/free
OPENROUTER_MODEL_BESTIE=openrouter/free
```

That makes it possible to route different personalities to different OpenRouter models later without changing their Python files.

## Add another agent

Create a file such as `agents/collector.py`:

```python
from shopper.agent import ShopperAgent

COLLECTOR_PROMPT = """You are Collector..."""

AGENT = ShopperAgent(
    slug="collector",
    display_name="collector",
    system_prompt=COLLECTOR_PROMPT,
)
```

That's it. The registry scans the `agents/` package on startup, so `shop.py` does not need to change.

If an agent needs second-hand search context, opt in:

```python
AGENT = ShopperAgent(
    slug="collector",
    display_name="collector",
    system_prompt=COLLECTOR_PROMPT,
    needs_web_search=True,
    needs_marketplace_search=True,
)
```

## Repository layout

```text
.
├── .devcontainer/devcontainer.json
├── .github/workflows/test.yml
├── agents/
│   ├── __init__.py
│   ├── bestie.py
│   └── mom.py
├── shopper/
│   ├── agent.py
│   ├── cli.py
│   ├── group_chat.py
│   ├── item_context.py
│   ├── marketplaces.py
│   ├── openrouter.py
│   ├── registry.py
│   └── web_search.py
├── tests/
├── AGENTS.md
├── README.md
└── shop.py
```

## Safety / reliability notes

A pasted URL is treated as untrusted input. The fetcher only accepts public `http(s)` URLs, rejects private/local/reserved network destinations, validates redirects, limits redirect count and download size, and only processes HTML-like responses.

Search and marketplace results are also treated as untrusted data. Public web search and eBay lookup are best-effort and may fail due to markup changes, blocking, regional behavior, or network conditions. Bestie prints only URLs returned by the search parser; the model does not generate the top-three link list. The model is explicitly told not to invent missing facts.

All agent replies are filtered before display to remove stray router/model metadata such as `Safety Check: safe`. If a completion contains only that boilerplate, the agent retries once for an actual in-character reply.

The default build does not enable OpenRouter server-side web search because that can carry separate search/provider charges. This keeps the default aligned with the free-model goal; the direct public search helpers can later be replaced by a paid/search API provider if desired.

This is still a prototype, not a hardened crawler or purchasing system.

## Test

```bash
pytest -q
```

## Good next extensions

- Add a retailer/search provider interface instead of one eBay helper.
- Normalize price, shipping, condition, and product identifiers.
- Let agents declare tool capabilities instead of a single marketplace flag.
- Add an optional local conversation/wishlist store.
- Add commands such as `/agents`, `/mute mom`, and `/invite collector`.
- Add a true tool-calling loop for OpenRouter models that support tool use.
