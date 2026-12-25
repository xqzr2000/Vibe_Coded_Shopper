"""Agentic browsing for the Shopper, built to move to BaseAgent later.

``core`` is plain Python on Playwright and imports nothing else from the
Shopper, so it can be copied into another project as one folder. Framework
layers (Pydantic AI tools for the Shopper, ``@tool`` wrappers for BaseAgent)
sit on top of it and stay thin.
"""

from shopper.browse.core import (
    Browser,
    BrowserError,
    Element,
    PageSnapshot,
    public_url_guard,
)

__all__ = ["Browser", "BrowserError", "Element", "PageSnapshot", "public_url_guard"]
