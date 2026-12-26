from __future__ import annotations

import ipaddress
import re
import os
import socket
from dataclasses import dataclass
from urllib.parse import urljoin, urlparse

import requests
from bs4 import BeautifulSoup


MAX_DOWNLOAD_BYTES = 1_000_000
MAX_CONTEXT_CHARS = 8_000
MAX_REDIRECTS = 5
USER_AGENT = "ShopperAgent/0.2 (+https://github.com/)"


class ItemContextError(RuntimeError):
    """Raised when an item URL cannot be safely inspected."""


class PageFetchError(ItemContextError):
    """The page is public and allowed, but the plain download failed (an HTTP error, a timeout).

    With browsing on, the chat goes on with just the URL, since the browser may still open
    a page that refuses plain downloads (raspberrypi.com answers them with HTTP 403).
    """


@dataclass(frozen=True)
class ItemContext:
    original_input: str
    kind: str
    context: str
    search_query: str


def looks_like_url(value: str) -> bool:
    try:
        parsed = urlparse(value.strip())
    except ValueError:
        return False
    return parsed.scheme in {"http", "https"} and bool(parsed.netloc)


def build_item_context(user_input: str) -> ItemContext:
    value = user_input.strip()
    if not value:
        raise ItemContextError("Please enter an item or a public http(s) URL.")

    if looks_like_url(value):
        try:
            context = fetch_public_page_context(value)
        except PageFetchError as exc:
            if os.getenv("SHOPPER_BROWSE", "1").strip() == "0":
                raise
            context = (f"Public page URL: {value}\n"
                       f"The page couldn't be downloaded directly ({exc}), so only the browser can read it.")
            return ItemContext(value, "url", context, _query_from_url(value))
        return ItemContext(value, "url", context, _search_query_from_context(context, value))

    return ItemContext(value, "text", f"User-described item: {value}", value)


def _query_from_url(url: str) -> str:
    """A rough item name from the URL's path, e.g. ".../products/raspberry-pi-5/" -> "raspberry pi 5"."""
    parts = [p for p in urlparse(url).path.split("/") if p]
    words = re.sub(r"[-_+]+", " ", parts[-1] if parts else urlparse(url).netloc).strip()
    return (re.sub(r"\.(html?|php|aspx?)$", "", words) or url)[:180]


def _search_query_from_context(context: str, fallback: str) -> str:
    for line in context.splitlines():
        if line.startswith("Page title: "):
            title = line.removeprefix("Page title: ").strip()
            if title:
                return title[:180]
    return fallback[:180]


def _validate_public_http_url(url: str) -> None:
    parsed = urlparse(url)
    if parsed.scheme not in {"http", "https"} or not parsed.hostname:
        raise ItemContextError("Only public http(s) URLs are supported.")

    try:
        port = parsed.port or (443 if parsed.scheme == "https" else 80)
        addresses = socket.getaddrinfo(parsed.hostname, port)
    except socket.gaierror as exc:
        raise ItemContextError(f"Could not resolve host: {parsed.hostname}") from exc

    for entry in addresses:
        ip_text = entry[4][0]
        ip = ipaddress.ip_address(ip_text)
        if not ip.is_global:
            raise ItemContextError("Private, local, or reserved network URLs are not allowed.")


def _download(url: str) -> tuple[str, str]:
    current_url = url
    session = requests.Session()
    session.headers.update({"User-Agent": USER_AGENT})

    for _ in range(MAX_REDIRECTS + 1):
        _validate_public_http_url(current_url)
        try:
            response = session.get(
                current_url,
                timeout=15,
                allow_redirects=False,
                stream=True,
            )
        except requests.RequestException as exc:
            raise PageFetchError(f"Could not fetch that page: {exc}") from exc

        if response.is_redirect or response.is_permanent_redirect:
            location = response.headers.get("Location")
            response.close()
            if not location:
                raise ItemContextError("The page redirected without a destination.")
            current_url = urljoin(current_url, location)
            continue

        if not response.ok:
            status = response.status_code
            response.close()
            raise PageFetchError(f"The page returned HTTP {status}.")

        content_type = response.headers.get("Content-Type", "").lower()
        if "text/html" not in content_type and "application/xhtml+xml" not in content_type:
            response.close()
            raise ItemContextError("That URL is not an HTML product/page we can inspect yet.")

        chunks: list[bytes] = []
        downloaded = 0
        for chunk in response.iter_content(chunk_size=16_384):
            if not chunk:
                continue
            remaining = MAX_DOWNLOAD_BYTES - downloaded
            if remaining <= 0:
                break
            chunks.append(chunk[:remaining])
            downloaded += min(len(chunk), remaining)
            if downloaded >= MAX_DOWNLOAD_BYTES:
                break

        encoding = response.encoding or "utf-8"
        final_url = response.url
        response.close()
        return b"".join(chunks).decode(encoding, errors="replace"), final_url

    raise ItemContextError("Too many redirects while opening that URL.")


def fetch_public_page_context(url: str) -> str:
    html, final_url = _download(url)
    soup = BeautifulSoup(html, "html.parser")

    for tag in soup(["script", "style", "noscript", "svg"]):
        tag.decompose()

    title = soup.title.get_text(" ", strip=True) if soup.title else ""

    description = ""
    for attrs in (
        {"name": "description"},
        {"property": "og:description"},
        {"name": "twitter:description"},
    ):
        tag = soup.find("meta", attrs=attrs)
        if tag and tag.get("content"):
            description = str(tag["content"]).strip()
            if description:
                break

    text = " ".join(soup.stripped_strings)
    text = " ".join(text.split())[:MAX_CONTEXT_CHARS]

    parts = [f"Source URL: {final_url}"]
    if title:
        parts.append(f"Page title: {title}")
    if description:
        parts.append(f"Page description: {description}")
    if text:
        parts.append(f"Visible page text (truncated): {text}")

    if len(parts) == 1:
        parts.append("No useful visible text could be extracted from the page.")

    return "\n".join(parts)
