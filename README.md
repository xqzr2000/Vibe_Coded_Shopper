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

Each shopping message costs three model calls (Bestie extracts the item and replies, and Mom replies), plus up to 8 more for Bestie's browsing.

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

## Agentic browsing

Bestie now browses before it answers. A small [Pydantic AI](https://ai.pydantic.dev/) loop on the same GLM model gets five tools (`web_search`, `open_page`, `read_page`, `click`, `type_text`) over a headless Chromium browser, at most 8 model calls per item. Each tool returns a trimmed snapshot instead of HTML: the page title and URL, up to 60 numbered links, buttons and fields, and about 3,000 characters of the page's main text. Only the newest snapshot stays in full; older ones shrink to a one-line note before each model call.

The links Bestie shows under "Pages I read" come from pages the browser actually opened, never from the model's text. If browsing can't start, hits its step cap or fails, Bestie falls back to the fixed DuckDuckGo search, as before.

A few rules keep the loop on track:

- `web_search` tries DuckDuckGo's HTML page, then DuckDuckGo Lite, then Bing, and keeps the first one that returns real results. If none does, it says so instead of showing an empty page, and the run log records what each engine returned.
- `open_page` only opens links that appeared on a page the browser saw, or the URL the user gave, so the model can't guess addresses.
- Bot checks, access-denied pages and 404s are labelled in the snapshot, so the model moves on instead of retrying.
- Tool calls run one at a time on the single tab, and on the last allowed step the model is only offered the answer.

While agents work, the chat prints short progress lines such as `mom> … pondering` or `bestie> … step 2/8: opening example.com`. Pydantic AI's startup banner and version check are turned off, so they don't appear mid-chat. Bestie and Mom keep replies to a line and at most three bullets, and leave links to the app: the "Pages I read" list and up to two second-hand eBay listings are printed by the Shopper itself.

| Setting | Default | What it does |
|---|---|---|
| `SHOPPER_BROWSE` | `1` | `0` turns browsing off and uses the fixed search |
| `SHOPPER_BROWSE_STEPS` | `8` | Most model calls per browsing run |
| `SHOPPER_RUNS_DIR` | `runs` | Where run logs are written |

The browser core (`shopper/browse/core.py`) refuses private and local addresses, never lists or fills password fields, only submits search boxes, and starts every run with a fresh browser and no saved cookies. It imports nothing else from the Shopper, so it can move to another project as one folder. The Codespace installs Chromium; locally, run `python -m playwright install chromium` once.

To test the browsing agent without the chat, run `python -m shopper.browse.bench`: nine fixed tasks that start from public pages (Kaggle competition pages and one scikit-learn docs page), each graded pass or fail. Five of them start on a competition's overview page and can only be answered from its Data tab, and two of those must return a fixed-field competition brief. Pages that build themselves with JavaScript are given up to 8 seconds to show their text before the snapshot is taken. The page a task gives is opened before the model's first step, and a plain-text answer is accepted as well as a structured one. See [docs/browsing-runbook.md](docs/browsing-runbook.md).

Every browsing tool takes an optional `note`, so the model can keep facts from a page before it moves on: older pages shrink to one line, but notes stay in view. `python -m shopper.browse.kaggle <competition URL>` reads a competition into a `CompetitionBrief` (competition, task, metric, data files, submission format, rules, sources), the fixed-field summary Jack can turn into prompts for the data-science and data-analyst agents.

### Run logs

Every browsing run writes one JSON trajectory to `runs/<date>/<run-id>.json`, in BaseAgent's log shape with Pydantic AI's message history inside: each tool call and the exact snapshot it returned, tokens and seconds per model call, the estimated cost, the answer, and why the run stopped (`answered`, `step_cap`, `quota` or `error`). After each run the chat prints a `shop> browse run ...` line with the totals and the file's path.

Run logs are meant to be committed and pushed for review. The writer never records environment variables or HTTP headers, replaces the API key and anything key-like with `[redacted]`, and CI fails if a committed run file still holds key-like text. You can run the same check yourself:

```bash
python -m shopper.browse.runlog check runs
```

`python -m shopper.browse.traj runs/<date>` prints a table of a batch's runs, and `python -m shopper.browse.push_runs` pushes today's run files to a `runs/<date>` branch for review. The steps for a test batch in the Codespace are in [docs/browsing-runbook.md](docs/browsing-runbook.md).

## Repository layout

```text
.
├── .devcontainer/devcontainer.json
├── .github/workflows/test.yml
├── docs/freeinference-runbook.md
├── docs/browsing-runbook.md
├── agents/
│   ├── __init__.py
│   ├── bestie.py
│   └── mom.py
├── shopper/
│   ├── agent.py
│   ├── browse/          # browser core, Pydantic AI loop, run logs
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
