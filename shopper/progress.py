"""Progress lines while agents work, so a slow model step doesn't look frozen.

The CLI sets a reporter; agents call ``report(speaker, text)``. With no
reporter set (tests, other callers) reports are dropped.
"""

from __future__ import annotations

from collections.abc import Callable

Reporter = Callable[[str, str], None]

_reporter: Reporter | None = None


def set_reporter(reporter: Reporter | None) -> None:
    global _reporter
    _reporter = reporter


def report(speaker: str, text: str) -> None:
    if _reporter is None:
        return
    try:
        _reporter(speaker, text)
    except Exception:  # a progress line must never break a turn
        pass
