"""shopper.compare: the same item with browsing on and off, graded on known facts (no network)."""

import json

from agents.bestie import BestieAgent
from shopper import compare
from shopper.browse.agent import BrowseResult, Source
from shopper.item_context import ItemContext
from tests.test_bestie_browse import fake_web_search

ITEM = compare.CompareItem("pi-page", "https://shop.example/pi", (("2.4ghz", "2.4 ghz"), ("16gb",)))


class Client:
    api_key = "sk-test-key-123"
    model = "glm"

    def complete(self, *, system_prompt, user_prompt, model=None):
        if "extract shopping product names" in system_prompt.lower():
            return "Raspberry Pi 5"
        return "Great pick.\n- It runs at 2.4 GHz."


def context(user_input):
    return ItemContext(user_input, "url", "Product page. RAM: 1GB to 16GB.", "Raspberry Pi 5")


def test_found_ignores_case_and_spacing():
    assert compare.found(ITEM.facts, "Quad-core @ 2.4GHz,  up to 16GB") == ["2.4ghz", "16gb"]
    assert compare.found(ITEM.facts, "nothing useful") == []


def test_items_cover_pages_and_names_for_each_product():
    ids = [i.id for i in compare.ITEMS]
    assert len(ids) == len(set(ids)) == 6
    assert sum(i.user_input.startswith("https://") for i in compare.ITEMS) == 3


def test_both_modes_are_graded_on_research_and_reply(monkeypatch):
    monkeypatch.setenv("SHOPPER_BROWSE", "0")
    agent = BestieAgent(slug="bestie", display_name="bestie", system_prompt="You are Bestie.")
    monkeypatch.setattr(agent.__class__, "browse_item", lambda self, **kw: BrowseResult(
        stop_reason="answered", summary="Broadcom BCM2712 @ 2.4GHz; 1GB to 16GB of RAM.",
        sources=[Source("Raspberry Pi 5", "https://shop.example/pi")]))
    kw = dict(client=Client(), bestie=agent, build_context=context, web_searcher=fake_web_search)
    browsed = compare.run_one(ITEM, "browse", **kw)
    searched = compare.run_one(ITEM, "search", **kw)
    assert browsed["research_facts"] == ["2.4ghz", "16gb"] and browsed["reply_facts"] == ["2.4ghz"]
    assert browsed["used_browsing"] and browsed["browse_stop"] == "answered"
    # The downloaded page counts as research too: it is part of what Bestie writes from.
    assert searched["research_facts"] == ["16gb"] and searched["browse_stop"] == ""
    assert "Fixed result" in searched["reply"]
    lines = compare.summary_lines([browsed, searched])
    assert "| pi-page | browse | 2/2 | 1/2 | 1 | used |" in lines[2]
    assert "| pi-page | search | 1/2 | 1/2 | 1 | - |" in lines[3]
    assert lines[4].startswith("browse: 2/2 facts in research, 1/2 in replies")


def test_a_broken_item_is_recorded_not_raised():
    def broken(user_input):
        raise RuntimeError("page gone")

    agent = BestieAgent(slug="bestie", display_name="bestie", system_prompt="You are Bestie.")
    row = compare.run_one(ITEM, "search", client=Client(), bestie=agent, build_context=broken,
                          web_searcher=fake_web_search)
    assert row["error"] == "RuntimeError: page gone"
    assert "error: pi-page (search): RuntimeError: page gone" in compare.summary_lines([row])


def test_results_are_saved_beside_the_run_logs_without_the_key(tmp_path):
    rows = [{"item": "pi-page", "mode": "search", "reply": "key sk-test-key-123", "seconds": 1.0}]
    path = compare.save(rows, model="glm", secrets=("sk-test-key-123",), runs_dir=tmp_path)
    assert path.parent.parent == tmp_path and path.name.startswith("compare-")
    data = json.loads(path.read_text())
    assert data["format"] == "shopper-compare" and "sk-test-key-123" not in path.read_text()


def test_the_report_skips_compare_files(tmp_path):
    from shopper.browse.traj import load_runs

    compare.save([], model="glm", runs_dir=tmp_path)
    assert load_runs([tmp_path]) == []


def test_list_needs_no_key(capsys):
    assert compare.main(["--list"]) == 0
    assert "rpi5-page: https://www.raspberrypi.com/products/raspberry-pi-5/" in capsys.readouterr().out
