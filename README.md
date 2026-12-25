# Vibe_Coded_Shopper

A terminal-first multi-agent shopping group chat, inspired by OpenClaw's modular agent approach. It runs on [FreeInference](https://freeinference.org/)'s free GLM model, with [Z.ai](https://z.ai/) as a backup you can switch to.

Instead of a single shopping assistant, the repo features a room full of distinct personalities. Each personality lives in its own Python file and talks to the model on its own.

## Putting the "Fail Fast, Iterate Faster" ideology into practice.

Vibe_Coded_Shopper launches the first project in the "Vibe Coded" series. Its goal is to deliver tangible code that can be tested, edited, and improved, with speed.

*This series is based on memos from brainstorming sessions with Wael.*

## Codespaces Quick Start: `python shop.py`

The full setup, including the Z.ai backup and how to check it works, is in [docs/freeinference-runbook.md](docs/freeinference-runbook.md).

### Step 0: Fork or clone this repository to GitHub.

### Step 1: Set up the FreeInference API key in GitHub Codespaces

**FreeInference account → API key → GitHub Codespaces secret → Environment variable → Your code**

1. Register at [FreeInference](https://freeinference.org/), a free research service run at Harvard SEAS.
2. In its dashboard, create an API key named `github-codespace`. It starts with `hyi-`.
3. In your GitHub repository, go to **Settings** → **Secrets and variables** → **Codespaces** → **New repository secret**.
4. Set the **Name** to `FREEINFERENCE_API_KEY`.
5. Paste your key into the **Value** field and click **Add secret**.

FreeInference's terms say prompts and responses may be logged and published for research, so only chat about public products here. Don't paste personal details, order history or anything from a signed-in account.

### Step 2: Spin up the Codespace

1. Click **Code** → **Codespaces** → **Create codespace on main**.
2. In the Codespace terminal, run: `python shop.py`

To run locally instead, copy `.env.example` to `.env`, put your key in `FREEINFERENCE_API_KEY`, then run `pip install -r requirements-dev.txt` and `python shop.py`. `.env` is ignored by git.


## Providers and models

| Setting | Default | What it does |
|---|---|---|
| `SHOPPER_PROVIDER` | `freeinference` | `freeinference` (main) or `zai` (backup) |
| `FREEINFERENCE_API_KEY` | | FreeInference key, starts with `hyi-` |
| `ZAI_API_KEY` | | Z.ai key, only needed for the backup |
| `SHOPPER_MODEL` | `glm-5.3-flash` | Model for every agent; both providers serve it |
| `SHOPPER_MODEL_<SLUG>` | | Per-agent override, e.g. `SHOPPER_MODEL_MOM` |
| `SHOPPER_REASONING_EFFORT` | | Optional, e.g. `low`; GLM always reasons, this sets how much |

Each shopping message costs three model calls: Bestie extracts the item and replies, and Mom replies.

FreeInference has a daily quota it doesn't publish. When it runs out, the chat shows a `shop> Notice:` line and stops that turn; calls work again after 00:00 UTC. The Shopper never switches providers by itself. To use the backup, set `SHOPPER_PROVIDER=zai` and `ZAI_API_KEY`, then restart.


## Current agents

### Mom — `agents/mom.py`

Mom's mission is simple: **try to convince you not to spend the money.**

She looks for practical reasons to skip or delay the purchase: duplication, maintenance, storage, subscriptions, depreciation, likely usage, opportunity cost, and simpler ways to solve the same need.

### Bestie — `agents/bestie.py`

Bestie takes the opposite side. Bestie:

- compliments your taste;
- uses the model to extract/normalize the concrete shopping item from text or fetched page context;
- searches DuckDuckGo's non-JavaScript HTML results for that normalized item;
- prints the **real search-result links immediately after the compliment**;
- points out what is genuinely appealing about the item using the retrieved context;
- performs a best-effort public eBay search for used options;
- surfaces promising second-hand alternatives;
- never calls something cheaper unless the available price context supports the comparison.

Bestie's product extraction and search orchestration live directly in `agents/bestie.py` (`extract_shopping_item`, `search_item`, and `format_search_links`) so future specialized agents can own different tools without bloating `shop.py`.

If public search or eBay blocks the request or changes its HTML, the chat keeps working and Bestie receives the search URL plus a clear failure note instead of fabricated results.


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

## Agentic browsing (in progress)

`shopper/browse/core.py` is a small Playwright wrapper for an agent loop: `search`, `open`, `snapshot`, `click` and `fill`. Instead of raw HTML, each step returns a trimmed snapshot: the page title and URL, up to 60 numbered links, buttons and fields, and about 3,000 characters of the page's main text. It refuses private and local addresses, never lists or fills password fields, and only submits search boxes. It imports nothing else from the Shopper, so it can move to another project as one folder.

It isn't wired into the agents yet. The Codespace installs Chromium for it; locally, run `python -m playwright install chromium` once. Without Chromium the browser tests are skipped.

## Repository layout

```text
.
├── .devcontainer/devcontainer.json
├── .github/workflows/test.yml
├── docs/freeinference-runbook.md
├── agents/
│   ├── __init__.py
│   ├── bestie.py
│   └── mom.py
├── shopper/
│   ├── agent.py
│   ├── browse/          # browser core for agentic browsing (Playwright)
│   ├── cli.py
│   ├── group_chat.py
│   ├── item_context.py
│   ├── llm.py
│   ├── marketplaces.py
│   ├── registry.py
│   └── web_search.py
├── tests/
├── AGENTS.md
├── README.md
└── shop.py
```

---

## Status Update

This repository will remain the original, beginner-friendly version. 

If you're curious about how the project has evolved, check out the latest demo below:


https://github.com/user-attachments/assets/403d02b2-12cd-426e-a047-d8bfab57e8dc

### LOL, ChatGPT just (20261030) made a side panel, so I don't need to develop this anymore. 

<img width="1920" height="1080" alt="ChatGPT_SidePanel" src="https://github.com/user-attachments/assets/725423a1-7000-41d5-80a5-ba78b1e864a8" />
