"""Progress lines: agents say what they're doing while they work."""

import asyncio
import os

from agents.bestie import BestieAgent
from shopper.browse.agent import describe_action, run_browse
from shopper.browse.runlog import RunRecorder
from shopper.cli import run_chat
from shopper.group_chat import GroupChat
from shopper.item_context import build_item_context
from shopper.progress import report, set_reporter
from tests.test_browse_agent import FakeBrowser, scripted
from tests.test_bestie_browse import FakeClient, fake_marketplace, fake_web_search


def test_pydantic_ai_banner_and_version_check_are_off():
    import shopper.browse  # noqa: F401

    assert os.environ.get("PYDANTIC_AI_NO_BANNER") == "1"
    assert os.environ.get("PYDANTIC_AI_NO_VERSION_CHECK") == "1"


def test_browse_loop_reports_each_step(tmp_path):
    lines = []
    model, _ = scripted(("web_search", {"query": "acme x1"}), ("click", {"ref": 1}), "answer")
    asyncio.run(run_browse("Research Acme X1", model=model, recorder=RunRecorder(task="t", runs_dir=tmp_path),
                           browser_factory=FakeBrowser, step_cap=8, progress=lines.append))
    assert lines == [
        "step 1/8: thinking",
        'step 1/8: searching "acme x1"',
        "step 2/8: deciding what to do next",
        "step 2/8: clicking [1]",
        "step 3/8: deciding what to do next",
    ]


def test_a_broken_progress_callback_does_not_break_the_run(tmp_path):
    def boom(text):
        raise RuntimeError("terminal gone")

    model, _ = scripted(("web_search", {"query": "acme x1"}), "answer")
    result = asyncio.run(run_browse("t", model=model, recorder=RunRecorder(task="t", runs_dir=tmp_path),
                                    browser_factory=FakeBrowser, progress=boom))
    assert result.answered


def test_describe_action():
    assert describe_action("open_page", {"url": "https://www.example.com/a?b=1"}) == "opening www.example.com"
    assert describe_action("type_text", {"ref": 3, "text": "x"}) == "typing into [3]"
    assert describe_action("read_page", {}) == "rereading the page"


def test_group_chat_says_who_is_working_before_each_turn():
    heard = []
    set_reporter(lambda speaker, text: heard.append((speaker, text)))
    try:
        agent = BestieAgent(slug="bestie", display_name="bestie", system_prompt="You are Bestie.",
                            working_text="looking into it")
        chat = GroupChat(client=FakeClient(), agents=[agent],
                         marketplace_searcher=fake_marketplace, web_searcher=fake_web_search)
        chat.respond_all(build_item_context("acme x1"))
    finally:
        set_reporter(None)
    assert heard[0] == ("bestie", "looking into it")
    assert ("bestie", "writing my reply") in heard


def test_mom_ponders():
    from agents.mom import AGENT as MOM

    assert MOM.working_text == "pondering"


def test_cli_prints_progress_lines_in_the_chat_voice():
    printed = []
    inputs = iter(["acme x1", "quit"])
    agent = BestieAgent(slug="bestie", display_name="bestie", system_prompt="You are Bestie.")
    run_chat(client=FakeClient(), input_fn=lambda prompt: next(inputs), output_fn=printed.append,
             agents=[agent], marketplace_searcher=fake_marketplace, web_searcher=fake_web_search)
    assert "bestie> … thinking" in printed
    assert "bestie> … writing my reply" in printed
    # The reporter is removed when the chat ends.
    report("bestie", "after the chat")
    assert "bestie> … after the chat" not in printed
