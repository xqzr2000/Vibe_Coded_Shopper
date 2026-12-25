"""Agentic browsing for the Shopper, built to move to BaseAgent later.

``core`` is plain Python on Playwright and imports nothing else from the
Shopper, so it can be copied into another project as one folder. Framework
layers (Pydantic AI tools for the Shopper, ``@tool`` wrappers for BaseAgent)
sit on top of it and stay thin.
"""

import os

# Pydantic AI prints a startup banner and checks for updates daily, both in the
# middle of the chat. Our own run logs cover what the banner offers. Set before
# Pydantic AI is imported or run; an explicit setting in the environment wins.
os.environ.setdefault("PYDANTIC_AI_NO_BANNER", "1")
os.environ.setdefault("PYDANTIC_AI_NO_VERSION_CHECK", "1")

from shopper.browse.core import (
    Browser,
    BrowserError,
    Element,
    PageSnapshot,
    public_url_guard,
)

__all__ = ["Browser", "BrowserError", "Element", "PageSnapshot", "public_url_guard"]
