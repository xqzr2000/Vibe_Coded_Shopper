"""Browser core: a small, token-aware Playwright wrapper for an agent loop.

The model never sees raw HTML. Each action returns a ``PageSnapshot``: the
page title and URL, a numbered list of the visible links, buttons and fields
(capped), and the page's main text (capped). The agent acts on an element by
its number (``ref``). Numbers are reassigned on every snapshot, so a ref from
an older snapshot is refused rather than clicking the wrong thing.

This module imports nothing from the rest of the Shopper on purpose: it is
meant to move to BaseAgent's ``packages/`` as one folder.

Safety rules kept here, not in prompts:

* Every main-frame navigation (typed URL, clicked link, redirect) goes through
  ``url_guard``. The default refuses anything but public http(s) addresses.
* Password fields are never listed and never filled.
* ``fill(..., submit=True)`` only presses Enter in a search field. Other forms
  are not submitted: the Shopper browses public pages, signed out.
* Each ``Browser`` uses a fresh browser context with no saved cookies.
"""

from __future__ import annotations

import ipaddress
import socket
from collections.abc import Callable
from dataclasses import dataclass, field
from typing import Any
from urllib.parse import quote_plus, urlparse

SEARCH_URL = "https://html.duckduckgo.com/html/?q={query}"
DEFAULT_MAX_ELEMENTS = 60
DEFAULT_MAX_TEXT_CHARS = 3_000
DEFAULT_TIMEOUT_MS = 15_000
MAX_NAME_CHARS = 80
REF_ATTR = "data-shopper-ref"

UrlGuard = Callable[[str], None]


class BrowserError(RuntimeError):
    """A browsing problem the agent should see and can recover from."""


# --------------------------------------------------------------------- guard


def public_url_guard(url: str) -> None:
    """Raise ``BrowserError`` unless ``url`` is a public http(s) address."""
    parsed = urlparse(url)
    if parsed.scheme not in {"http", "https"} or not parsed.hostname:
        raise BrowserError(f"Only public http(s) URLs can be opened, not {url!r}.")
    try:
        port = parsed.port or (443 if parsed.scheme == "https" else 80)
        addresses = socket.getaddrinfo(parsed.hostname, port)
    except (socket.gaierror, ValueError) as exc:
        raise BrowserError(f"Could not resolve host: {parsed.hostname}") from exc
    for entry in addresses:
        if not ipaddress.ip_address(entry[4][0]).is_global:
            raise BrowserError("Private, local, or reserved network addresses are not allowed.")


# ------------------------------------------------------------------ snapshot


@dataclass(frozen=True)
class Element:
    """One visible interactive element, as the model sees it."""

    ref: int
    role: str  # link, button, textbox, searchbox, checkbox, combobox, ...
    name: str
    href: str | None = None
    value: str | None = None
    is_search: bool = False
    disabled: bool = False

    def render(self) -> str:
        line = f"[{self.ref}] {self.role} {_quote(self.name)}"
        if self.value:
            line += f" = {_quote(self.value)}"
        if self.disabled:
            line += " (disabled)"
        if self.href:
            line += f" -> {self.href}"
        return line


@dataclass(frozen=True)
class PageSnapshot:
    url: str
    title: str
    elements: list[Element] = field(default_factory=list)
    total_elements: int = 0
    text: str = ""
    total_text_chars: int = 0

    def render(self) -> str:
        """The exact text sent to the model."""
        lines = [f"Page: {self.title or '(no title)'}", f"URL: {self.url}"]
        shown = len(self.elements)
        if self.total_elements > shown:
            lines.append(f"Elements (showing {shown} of {self.total_elements}):")
        else:
            lines.append(f"Elements ({shown}):")
        lines.extend(element.render() for element in self.elements)
        if not self.elements:
            lines.append("(none)")
        if self.total_text_chars > len(self.text):
            lines.append(f"Text (first {len(self.text)} of {self.total_text_chars} chars):")
        else:
            lines.append("Text:")
        lines.append(self.text or "(no visible text)")
        return "\n".join(lines)

    @property
    def approx_tokens(self) -> int:
        """Rough size of ``render()`` (4 characters per token) for run logs."""
        return max(1, len(self.render()) // 4)


def _quote(value: str) -> str:
    return '"' + value.replace('"', "'") + '"'


def clean_text(text: str, max_chars: int) -> tuple[str, int]:
    """Collapse whitespace and cut to ``max_chars``; return (text, full length)."""
    collapsed = " ".join(text.split())
    return collapsed[:max_chars], len(collapsed)


def build_snapshot(
    raw: dict[str, Any],
    *,
    max_elements: int = DEFAULT_MAX_ELEMENTS,
    max_text_chars: int = DEFAULT_MAX_TEXT_CHARS,
) -> PageSnapshot:
    """Turn the in-page scan (see ``_SCAN_JS``) into a capped ``PageSnapshot``.

    Pure Python, so the trimming rules are tested without a browser.
    """
    elements: list[Element] = []
    seen: set[tuple[str, str, str | None]] = set()
    raw_elements = raw.get("elements", [])
    for item in raw_elements:
        role = str(item.get("role") or "element")
        if role == "password":
            continue
        name = " ".join(str(item.get("name") or "").split())[:MAX_NAME_CHARS]
        href = item.get("href") or None
        if role == "link" and not name and not href:
            continue
        key = (role, name, href)
        if role == "link" and key in seen:
            continue  # the same link repeated (logo + title) costs tokens, adds nothing
        seen.add(key)
        if len(elements) < max_elements:
            elements.append(
                Element(
                    ref=int(item["ref"]),
                    role=role,
                    name=name or "(unnamed)",
                    href=href,
                    value=(" ".join(str(item["value"]).split())[:MAX_NAME_CHARS] or None)
                    if item.get("value")
                    else None,
                    is_search=bool(item.get("is_search")),
                    disabled=bool(item.get("disabled")),
                )
            )
    text, total_chars = clean_text(str(raw.get("text") or ""), max_text_chars)
    return PageSnapshot(
        url=str(raw.get("url") or ""),
        title=" ".join(str(raw.get("title") or "").split()),
        elements=elements,
        total_elements=len(seen),
        text=text,
        total_text_chars=total_chars,
    )


# Runs in the page. Numbers every visible interactive element (clearing old
# numbers first) and returns what the model needs to pick one.
_SCAN_JS = """
(refAttr) => {
  document.querySelectorAll('[' + refAttr + ']').forEach(e => e.removeAttribute(refAttr));
  const selector = 'a[href], button, input, textarea, select, ' +
    '[role=button], [role=link], [role=searchbox], [role=textbox], [role=combobox], ' +
    '[role=checkbox], [role=tab], [role=menuitem]';
  const visible = (el) => {
    if (el.closest('[aria-hidden="true"]')) return false;
    const style = window.getComputedStyle(el);
    if (style.visibility === 'hidden' || style.display === 'none') return false;
    return el.getClientRects().length > 0;
  };
  const labelFor = (el) => {
    if (el.id) {
      const label = document.querySelector('label[for="' + CSS.escape(el.id) + '"]');
      if (label) return label.innerText;
    }
    const wrap = el.closest('label');
    return wrap ? wrap.innerText : '';
  };
  const nameOf = (el) => {
    const labelled = el.getAttribute('aria-labelledby');
    if (labelled) {
      const parts = labelled.split(/\\s+/).map(id => document.getElementById(id))
        .filter(Boolean).map(n => n.innerText);
      if (parts.length) return parts.join(' ');
    }
    const img = el.querySelector && el.querySelector('img[alt]');
    return el.getAttribute('aria-label') || el.innerText || labelFor(el) ||
      (img ? img.getAttribute('alt') : '') || el.getAttribute('placeholder') ||
      el.getAttribute('title') || el.getAttribute('name') ||
      ((el.type === 'submit' || el.type === 'button') ? el.value : '') || '';
  };
  const roleOf = (el) => {
    const explicit = el.getAttribute('role');
    if (explicit) return explicit;
    const tag = el.tagName.toLowerCase();
    if (tag === 'a') return 'link';
    if (tag === 'button') return 'button';
    if (tag === 'select') return 'combobox';
    if (tag === 'textarea') return 'textbox';
    const type = (el.getAttribute('type') || 'text').toLowerCase();
    if (type === 'password') return 'password';
    if (['submit', 'button', 'reset', 'image'].includes(type)) return 'button';
    if (type === 'checkbox' || type === 'radio') return type;
    if (type === 'search') return 'searchbox';
    if (type === 'hidden') return 'hidden';
    return 'textbox';
  };
  const isSearch = (el, role) => {
    if (role === 'searchbox') return true;
    if (role !== 'textbox') return false;
    if (el.closest('[role=search]')) return true;
    const hint = ((el.getAttribute('name') || '') + ' ' + (el.id || '') + ' ' +
      (el.getAttribute('placeholder') || '') + ' ' + (el.getAttribute('aria-label') || '')).toLowerCase();
    return /(^|\\W)(q|query|search)(\\W|$)/.test(hint) || hint.includes('search');
  };
  const out = [];
  let ref = 0;
  for (const el of document.querySelectorAll(selector)) {
    const role = roleOf(el);
    if (role === 'hidden' || !visible(el)) continue;
    ref += 1;
    el.setAttribute(refAttr, String(ref));
    const fieldLike = ['textbox', 'searchbox', 'combobox'].includes(role);
    out.push({
      ref,
      role,
      name: nameOf(el),
      href: role === 'link' && el.href ? el.href : null,
      value: fieldLike && role !== 'password' ? (el.value || '') : '',
      is_search: isSearch(el, role),
      disabled: !!el.disabled,
    });
  }
  const main = document.querySelector('main, [role=main], article') || document.body;
  return {
    url: location.href,
    title: document.title,
    elements: out,
    text: main ? main.innerText : '',
  };
}
"""


# ------------------------------------------------------------------- browser


class Browser:
    """One headless Chromium page for one agent run.

    Use it as an async context manager::

        async with Browser() as browser:
            snap = await browser.search("Sony WH-1000XM6")
            snap = await browser.click(3)
            print(snap.render())
    """

    def __init__(
        self,
        *,
        headless: bool = True,
        max_elements: int = DEFAULT_MAX_ELEMENTS,
        max_text_chars: int = DEFAULT_MAX_TEXT_CHARS,
        timeout_ms: int = DEFAULT_TIMEOUT_MS,
        url_guard: UrlGuard = public_url_guard,
        search_url: str = SEARCH_URL,
        executable_path: str | None = None,
    ) -> None:
        self.headless = headless
        self.max_elements = max_elements
        self.max_text_chars = max_text_chars
        self.timeout_ms = timeout_ms
        self.url_guard = url_guard
        self.search_url = search_url
        self.executable_path = executable_path
        self._playwright: Any = None
        self._browser: Any = None
        self._context: Any = None
        self._page: Any = None
        self._last: PageSnapshot | None = None
        self._blocked: str | None = None

    # -- lifecycle

    async def start(self) -> "Browser":
        from playwright.async_api import async_playwright

        self._playwright = await async_playwright().start()
        self._browser = await self._playwright.chromium.launch(
            headless=self.headless, executable_path=self.executable_path
        )
        self._context = await self._browser.new_context(accept_downloads=False)
        self._context.set_default_timeout(self.timeout_ms)
        await self._context.route("**/*", self._route)
        self._page = await self._context.new_page()
        return self

    async def close(self) -> None:
        for closer in (self._context, self._browser):
            if closer is not None:
                try:
                    await closer.close()
                except Exception:  # pragma: no cover - best effort on shutdown
                    pass
        if self._playwright is not None:
            await self._playwright.stop()
        self._playwright = self._browser = self._context = self._page = None

    async def __aenter__(self) -> "Browser":
        return await self.start()

    async def __aexit__(self, *exc: object) -> None:
        await self.close()

    async def _route(self, route: Any) -> None:
        request = route.request
        try:
            main_frame = request.is_navigation_request() and request.frame.parent_frame is None
        except Exception:  # a request with no frame (service worker): not a navigation
            main_frame = False
        if main_frame:
            try:
                self.url_guard(request.url)
            except BrowserError as exc:
                self._blocked = str(exc)
                await route.abort("blockedbyclient")
                return
        await route.continue_()

    @property
    def page(self) -> Any:
        if self._page is None:
            raise BrowserError("The browser is not started.")
        return self._page

    # -- actions the agent can take

    async def search(self, query: str) -> PageSnapshot:
        """Run a web search and return the results page."""
        query = " ".join(query.split())
        if not query:
            raise BrowserError("The search query is empty.")
        return await self.open(self.search_url.format(query=quote_plus(query)))

    async def open(self, url: str) -> PageSnapshot:
        """Open a public http(s) URL."""
        self.url_guard(url)
        await self._navigate(lambda: self.page.goto(url, wait_until="domcontentloaded"))
        return await self.snapshot()

    async def snapshot(self) -> PageSnapshot:
        """Number the page's visible elements and return the trimmed view."""
        try:
            raw = await self.page.evaluate(_SCAN_JS, REF_ATTR)
        except Exception as exc:
            raise BrowserError(f"Could not read the page: {exc}") from exc
        self._last = build_snapshot(
            raw, max_elements=self.max_elements, max_text_chars=self.max_text_chars
        )
        return self._last

    async def click(self, ref: int) -> PageSnapshot:
        """Click an element by its number from the latest snapshot."""
        element = self._element(ref)
        if element.disabled:
            raise BrowserError(f"Element [{ref}] is disabled.")
        if element.href and urlparse(element.href).scheme in {"http", "https"}:
            # Follow links in this page, never in a pop-up tab, and guard them first.
            return await self.open(element.href)
        locator = self.page.locator(f"[{REF_ATTR}='{ref}']")
        await self._navigate(lambda: locator.click())
        return await self.snapshot()

    async def fill(self, ref: int, text: str, *, submit: bool = False) -> PageSnapshot:
        """Type into a field; ``submit`` presses Enter, for search fields only."""
        element = self._element(ref)
        if element.role not in {"textbox", "searchbox", "combobox"}:
            raise BrowserError(f"Element [{ref}] is a {element.role}, not a text field.")
        if submit and not element.is_search:
            raise BrowserError("Only search fields can be submitted; other forms stay unsent.")
        locator = self.page.locator(f"[{REF_ATTR}='{ref}']")
        try:
            await locator.fill(text)
        except Exception as exc:
            raise BrowserError(f"Could not type into [{ref}]: {exc}") from exc
        if submit:
            await self._navigate(lambda: locator.press("Enter"))
        return await self.snapshot()

    # -- helpers

    def _element(self, ref: int) -> Element:
        if self._last is None:
            raise BrowserError("No page is open yet. Search or open a URL first.")
        for element in self._last.elements:
            if element.ref == ref:
                return element
        raise BrowserError(
            f"Element [{ref}] is not in the latest snapshot. Use a number from the newest page."
        )

    async def _navigate(self, action: Callable[[], Any]) -> None:
        self._blocked = None
        try:
            await action()
            await self.page.wait_for_load_state("domcontentloaded")
        except Exception as exc:
            if self._blocked:
                raise BrowserError(self._blocked) from exc
            raise BrowserError(f"The page did not load: {exc}") from exc
        if self._blocked:
            raise BrowserError(self._blocked)
