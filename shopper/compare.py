"""Does agentic browsing help Bestie? Run the same items with browsing on and off.

    python -m shopper.compare            # all items, both modes
    python -m shopper.compare --list     # the items and the facts each one is graded on
    python -m shopper.compare --item rpi5-page

Each item is a public product, given either as its page (a URL item) or as a name
(a text item). For each one Bestie runs twice: once browsing (``SHOPPER_BROWSE=1``)
and once with the fixed search only (``SHOPPER_BROWSE=0``). The eBay lookup is
skipped in both, since it answers HTTP 403 from the Codespace, so the only
difference is how Bestie researched the item.

Each run is graded on facts with a known answer, read from the item's own spec
page on 2026-12-25: how many of them reached what Bestie wrote its reply from
(the page text the Shopper downloaded for a URL item, plus her research), and
how many made it into the reply. The results go to
``runs/<date>/compare-<time>.json``, next to the browsing run logs, so
``python -m shopper.browse.push_runs`` pushes them for review.
"""

from __future__ import annotations

import argparse
import json
import os
import re
import sys
import time
from dataclasses import dataclass
from datetime import datetime, timezone
from pathlib import Path
from typing import Any, Callable

URL_RE = re.compile(r"https?://\S+")


@dataclass(frozen=True)
class CompareItem:
    id: str
    user_input: str  # what the user types into the chat
    facts: tuple[tuple[str, ...], ...]  # each fact: any one of these spellings counts


RPI5 = (("2.4ghz", "2.4 ghz"), ("cortex-a76", "cortex a76"), ("16gb", "16 gb"))
STEAM_DECK = (("7.4",), ("90hz", "90 hz"), ("50whr", "50 whr", "50wh", "50 wh"))
MAC_STUDIO = (("m5 max",), ("m5 ultra",), ("512gb", "512 gb"))

ITEMS: tuple[CompareItem, ...] = (
    CompareItem("rpi5-page", "https://www.raspberrypi.com/products/raspberry-pi-5/", RPI5),
    CompareItem("steam-deck-page", "https://www.steamdeck.com/en/tech", STEAM_DECK),
    CompareItem("mac-studio-page", "https://www.apple.com/mac-studio/specs/", MAC_STUDIO),
    CompareItem("rpi5-text", "Raspberry Pi 5", RPI5),
    CompareItem("steam-deck-text", "Steam Deck OLED", STEAM_DECK),
    CompareItem("mac-studio-text", "Apple Mac Studio", MAC_STUDIO),
)
MODES = ("browse", "search")


def found(facts: tuple[tuple[str, ...], ...], text: str) -> list[str]:
    """The facts (by their first spelling) that appear in ``text``."""
    low = " ".join(text.lower().split())
    return [group[0] for group in facts if any(alt in low for alt in group)]


def no_marketplace(query: str):
    from shopper.marketplaces import MarketplaceSearchResult

    return MarketplaceSearchResult(marketplace="eBay", query=query, search_url="",
                                   error="Skipped in shopper.compare (eBay answers 403 here).")


def run_one(item: CompareItem, mode: str, *, client: Any, bestie: Any,
            build_context: Callable[[str], Any], web_searcher: Callable[[str], Any]) -> dict[str, Any]:
    """Bestie's turn on one item in one mode, graded."""
    os.environ["SHOPPER_BROWSE"] = "1" if mode == "browse" else "0"
    started = time.monotonic()
    row: dict[str, Any] = {"item": item.id, "mode": mode, "input": item.user_input}
    try:
        context = build_context(item.user_input)
        reply = bestie.run_turn(client=client, item=context, history=[],
                                marketplace_searcher=no_marketplace, web_searcher=web_searcher)
    except Exception as exc:  # one broken item must not stop the batch
        row.update(error=f"{type(exc).__name__}: {exc}", seconds=round(time.monotonic() - started, 1),
                   research_facts=[], reply_facts=[], links=0)
        return row
    # Bestie writes from the page it was given (URL items) as well as from its research.
    research = "\n\n".join(x for x in (getattr(context, "context", ""), bestie.last_turn.get("research", "")) if x)
    browse = bestie.last_turn.get("browse")
    row.update(
        seconds=round(time.monotonic() - started, 1),
        research_facts=found(item.facts, research),
        reply_facts=found(item.facts, reply),
        facts=len(item.facts),
        links=len(set(URL_RE.findall(reply))),
        browse_stop=(browse.stop_reason if browse is not None else
                     ("not started" if mode == "browse" else "")),
        used_browsing=bool(browse is not None and browse.answered and browse.sources),
        browse_log=(str(browse.recorder.path) if browse is not None and browse.recorder else ""),
        research=research,
        reply=reply,
    )
    return row


def summary_lines(rows: list[dict[str, Any]]) -> list[str]:
    lines = ["| Item | Mode | Facts in research | Facts in reply | Links | Browsing | Time |",
             "|---|---|---|---|---|---|---|"]
    for r in rows:
        total = r.get("facts", 0)
        if r.get("error"):
            lines.append(f"| {r['item']} | {r['mode']} | error | error | - | - | {r['seconds']:.0f}s |")
            continue
        browsing = "-" if r["mode"] == "search" else (
            "used" if r["used_browsing"] else f"fell back ({r['browse_stop']})")
        lines.append(f"| {r['item']} | {r['mode']} | {len(r['research_facts'])}/{total} | "
                     f"{len(r['reply_facts'])}/{total} | {r['links']} | {browsing} | {r['seconds']:.0f}s |")
    for mode in MODES:
        mine = [r for r in rows if r["mode"] == mode and not r.get("error")]
        if mine:
            got = sum(len(r["research_facts"]) for r in mine)
            said = sum(len(r["reply_facts"]) for r in mine)
            of = sum(r["facts"] for r in mine)
            lines.append(f"{mode}: {got}/{of} facts in research, {said}/{of} in replies, "
                         f"{sum(r['seconds'] for r in mine):.0f}s.")
    errors = [r for r in rows if r.get("error")]
    lines += [f"error: {r['item']} ({r['mode']}): {r['error'][:160]}" for r in errors]
    return lines


def save(rows: list[dict[str, Any]], *, model: str, secrets: tuple[str, ...] = (),
         runs_dir: Path | None = None) -> Path:
    from shopper.browse.runlog import scrub

    now = datetime.now(timezone.utc)
    folder = Path(runs_dir or os.getenv("SHOPPER_RUNS_DIR", "runs")) / now.strftime("%Y-%m-%d")
    folder.mkdir(parents=True, exist_ok=True)
    path = folder / f"compare-{now.strftime('%Y%m%dT%H%M%SZ')}.json"
    record = {"format": "shopper-compare", "started_at": now.isoformat(), "model": model,
              "items": [{"id": i.id, "input": i.user_input, "facts": [list(f) for f in i.facts]}
                        for i in ITEMS], "rows": rows}
    path.write_text(scrub(json.dumps(record, indent=2, ensure_ascii=False, default=str), secrets) + "\n",
                    encoding="utf-8")
    return path


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="Run Bestie with browsing on and off.")
    parser.add_argument("--item", action="append", default=[], help="run only this item id")
    parser.add_argument("--list", action="store_true", help="list the items and exit")
    args = parser.parse_args(argv)
    if args.list:
        for item in ITEMS:
            print(f"{item.id}: {item.user_input}\n    facts: " + ", ".join(f[0] for f in item.facts))
        return 0
    known = {i.id: i for i in ITEMS}
    unknown = [i for i in args.item if i not in known]
    if unknown:
        print("Unknown item: " + ", ".join(unknown) + ". Use --list.")
        return 2
    items = [known[i] for i in args.item] if args.item else list(ITEMS)

    from dotenv import load_dotenv

    from shopper.item_context import build_item_context
    from shopper.llm import LLMClient, LLMError
    from shopper.progress import set_reporter
    from shopper.registry import discover_agents
    from shopper.web_search import search_public_web

    load_dotenv()
    try:
        client = LLMClient.from_env()
    except LLMError as exc:
        print(f"Setup error: {exc}")
        return 2
    bestie = next(a for a in discover_agents() if a.slug == "bestie")
    set_reporter(lambda speaker, text: print(f"  {speaker}> … {text}"))
    print(f"compare> Using {client.provider.label} with {client.model}; "
          f"{len(items)} items, browsing on and off.")
    rows = []
    try:
        for item in items:
            for mode in MODES:
                print(f"compare> {item.id}, {mode}")
                rows.append(run_one(item, mode, client=client, bestie=bestie,
                                    build_context=build_item_context, web_searcher=search_public_web))
                bestie.notes.clear()
    finally:
        set_reporter(None)
    print()
    print("\n".join(summary_lines(rows)))
    path = save(rows, model=client.model, secrets=(client.api_key,))
    print(f"\ncompare> Saved {path}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
