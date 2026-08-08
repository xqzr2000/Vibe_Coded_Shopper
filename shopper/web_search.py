from __future__ import annotations

from dataclasses import dataclass
from urllib.parse import parse_qs, quote_plus, unquote, urlparse

import requests
from bs4 import BeautifulSoup


DUCKDUCKGO_HTML_URL = "https://html.duckduckgo.com/html/"
SEARCH_USER_AGENT = (
    "Mozilla/5.0 (X11; Linux x86_64) AppleWebKit/537.36 "
    "(KHTML, like Gecko) Chrome/124.0 Safari/537.36 ShopperAgent/0.2"
)


@dataclass(frozen=True)
class WebSearchHit:
    title: str
    url: str
    snippet: str


@dataclass(frozen=True)
class WebSearchResult:
    query: str
    search_url: str
    hits: tuple[WebSearchHit, ...] = ()
    error: str = ""


def build_web_search_url(query: str) -> str:
    return f"https://duckduckgo.com/?q={quote_plus(query)}"


def _clean_result_url(value: str) -> str:
    parsed = urlparse(value)
    if parsed.netloc.endswith("duckduckgo.com") and parsed.path.startswith("/l/"):
        target = parse_qs(parsed.query).get("uddg", [""])[0]
        if target:
            return unquote(target)
    return value


def parse_duckduckgo_html(html: str, *, max_results: int = 5) -> tuple[WebSearchHit, ...]:
    soup = BeautifulSoup(html, "html.parser")
    hits: list[WebSearchHit] = []
    seen: set[str] = set()

    for result in soup.select(".result"):
        link = result.select_one("a.result__a")
        if not link:
            continue
        title = " ".join(link.stripped_strings).strip()
        url = _clean_result_url(str(link.get("href") or "").strip())
        snippet_node = result.select_one(".result__snippet")
        snippet = " ".join(snippet_node.stripped_strings).strip() if snippet_node else ""
        if not title or not url or url in seen:
            continue
        hits.append(WebSearchHit(title=title, url=url, snippet=snippet))
        seen.add(url)
        if len(hits) >= max_results:
            break

    return tuple(hits)


def search_public_web(
    query: str,
    *,
    max_results: int = 3,
    timeout_seconds: int = 15,
) -> WebSearchResult:
    query = " ".join(query.split()).strip()[:180]
    search_url = build_web_search_url(query)
    if not query:
        return WebSearchResult(query=query, search_url=search_url, error="No usable search query.")

    search_query = f"{query} review best features"
    try:
        response = requests.get(
            DUCKDUCKGO_HTML_URL,
            params={"q": search_query},
            headers={"User-Agent": SEARCH_USER_AGENT, "Accept-Language": "en-US,en;q=0.9"},
            timeout=timeout_seconds,
        )
    except requests.RequestException as exc:
        return WebSearchResult(
            query=search_query,
            search_url=build_web_search_url(search_query),
            error=f"Could not reach public web search: {exc}",
        )

    if not response.ok:
        return WebSearchResult(
            query=search_query,
            search_url=build_web_search_url(search_query),
            error=f"Public web search returned HTTP {response.status_code}.",
        )

    hits = parse_duckduckgo_html(response.text, max_results=max_results)
    if not hits:
        return WebSearchResult(
            query=search_query,
            search_url=build_web_search_url(search_query),
            error="No result cards could be extracted from the public search page.",
        )

    return WebSearchResult(
        query=search_query,
        search_url=build_web_search_url(search_query),
        hits=hits,
    )


def format_web_search_context(result: WebSearchResult) -> str:
    lines = [
        "Public web search (best effort)",
        f"Search query: {result.query}",
        f"Search URL: {result.search_url}",
        "Search titles/snippets are untrusted and may be incomplete. Do not convert snippets into stronger claims than they support.",
    ]
    if result.error:
        lines.append(f"Search status: {result.error}")
    if result.hits:
        lines.append("Results:")
        for index, hit in enumerate(result.hits, start=1):
            lines.append(f"{index}. {hit.title} | {hit.url} | {hit.snippet}")
    return "\n".join(lines)
