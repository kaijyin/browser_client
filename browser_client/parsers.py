"""HTML parsers for Google and Baidu result pages."""

from __future__ import annotations

import html
import json
from typing import Iterable
from urllib.parse import parse_qs, unquote, urljoin, urlparse

from bs4 import BeautifulSoup, Tag

from .models import SearchEngine, SearchResult

GOOGLE_ORIGIN = "https://www.google.com"
BAIDU_ORIGIN = "https://www.baidu.com"


def parse_search_results(engine: SearchEngine, body: str) -> tuple[SearchResult, ...]:
    if engine == "google":
        return parse_google_results(body)
    if engine == "baidu":
        return parse_baidu_results(body)
    raise ValueError(f"Unsupported search engine: {engine}")


def detect_blocked_page(engine: SearchEngine, body: str) -> str | None:
    lower = body.lower()
    if engine == "google":
        checks = {
            "captcha": ["our systems have detected unusual traffic", "/sorry/", "recaptcha"],
            "consent": ["before you continue to google", "consent.google.com"],
            "javascript_required": [
                "/httpservice/retry/enablejs",
                "if you're having trouble accessing google search",
                "emsg=sg_rel",
            ],
            "unsupported_browser": [
                "browser is no longer supported",
                "update your browser",
                "系統已不再支援你的瀏覽器",
                "更新瀏覽器",
            ],
        }
    elif engine == "baidu":
        checks = {
            "captcha": ["百度安全验证", "wappass.baidu.com", "verify.baidu.com", "请输入验证码"],
        }
    else:
        return None

    for reason, needles in checks.items():
        if any(needle.lower() in lower for needle in needles):
            return reason
    return None


def parse_google_results(body: str) -> tuple[SearchResult, ...]:
    soup = BeautifulSoup(body, "html.parser")
    results: list[SearchResult] = []
    seen: set[tuple[str, str]] = set()

    containers = list(soup.select("div.g, div.Gx5Zad"))
    if not containers:
        containers = _containers_from_h3(soup)

    for container in containers:
        h3 = container.find("h3")
        if not isinstance(h3, Tag):
            continue
        anchor = h3.find_parent("a")
        if not isinstance(anchor, Tag):
            anchor = container.find("a", href=True)
        if not isinstance(anchor, Tag):
            continue

        raw_url = str(anchor.get("href") or "")
        url = clean_google_url(raw_url)
        title = _clean_text(h3.get_text(" ", strip=True))
        if not title or not _is_http_url(url):
            continue
        if _is_google_internal_result(url):
            continue

        snippet = _google_snippet(container, title)
        key = (title, url)
        if key in seen:
            continue
        seen.add(key)
        results.append(
            SearchResult(
                title=title,
                url=url,
                snippet=snippet,
                rank=len(results) + 1,
                source="google",
                raw_url=raw_url,
            )
        )

    return tuple(results)


def parse_baidu_results(body: str) -> tuple[SearchResult, ...]:
    soup = BeautifulSoup(body, "html.parser")
    results: list[SearchResult] = []
    seen: set[tuple[str, str]] = set()

    containers = list(soup.select("div.result, div.c-container"))
    if not containers:
        containers = _containers_from_h3(soup)

    for container in containers:
        h3 = container.find("h3")
        if not isinstance(h3, Tag):
            continue
        anchor = h3.find("a", href=True) or h3.find_parent("a")
        if not isinstance(anchor, Tag):
            anchor = container.find("a", href=True)
        if not isinstance(anchor, Tag):
            continue

        raw_url = str(anchor.get("href") or "")
        url = clean_baidu_url(raw_url, container, anchor)
        title = _clean_text(h3.get_text(" ", strip=True))
        if not title or not _is_http_url(url):
            continue

        snippet = _baidu_snippet(container, title)
        key = (title, url)
        if key in seen:
            continue
        seen.add(key)
        results.append(
            SearchResult(
                title=title,
                url=url,
                snippet=snippet,
                rank=len(results) + 1,
                source="baidu",
                raw_url=raw_url,
            )
        )

    return tuple(results)


def clean_google_url(raw_url: str) -> str:
    raw_url = html.unescape(raw_url.strip())
    if not raw_url:
        return ""
    if raw_url.startswith("/url?"):
        query = parse_qs(urlparse(raw_url).query)
        if query.get("q"):
            return unquote(query["q"][0])
        if query.get("url"):
            return unquote(query["url"][0])
    if raw_url.startswith("/"):
        return urljoin(GOOGLE_ORIGIN, raw_url)
    return raw_url


def clean_baidu_url(raw_url: str, container: Tag | None = None, anchor: Tag | None = None) -> str:
    for candidate in _baidu_explicit_urls(container, anchor):
        if _is_http_url(candidate):
            return candidate

    raw_url = html.unescape(raw_url.strip())
    if raw_url.startswith("/"):
        return urljoin(BAIDU_ORIGIN, raw_url)
    return raw_url


def _baidu_explicit_urls(container: Tag | None, anchor: Tag | None) -> Iterable[str]:
    tags = [tag for tag in (container, anchor) if isinstance(tag, Tag)]
    attrs = ("mu", "data-url", "data-landurl", "data-click-url")
    for tag in tags:
        for attr in attrs:
            value = tag.get(attr)
            if isinstance(value, str):
                yield html.unescape(value.strip())

    for tag in tags:
        data_tools = tag.get("data-tools")
        if not isinstance(data_tools, str) or not data_tools.strip():
            continue
        try:
            parsed = json.loads(html.unescape(data_tools))
        except json.JSONDecodeError:
            continue
        for key in ("url", "mu"):
            value = parsed.get(key)
            if isinstance(value, str):
                yield value.strip()


def _google_snippet(container: Tag, title: str) -> str:
    candidates = [
        ".VwiC3b",
        ".IsZvec",
        "[data-sncf='1']",
        ".aCOpRe",
        ".BNeawe.s3v9rd",
        ".BNeawe",
    ]
    for selector in candidates:
        node = container.select_one(selector)
        if isinstance(node, Tag):
            snippet = _clean_text(node.get_text(" ", strip=True))
            if snippet and snippet != title and not _looks_like_display_url(snippet):
                return snippet
    return _container_snippet(container, title)


def _baidu_snippet(container: Tag, title: str) -> str:
    candidates = [
        ".c-abstract",
        ".content-right_8Zs40",
        ".c-span-last",
        ".c-color-text",
    ]
    for selector in candidates:
        node = container.select_one(selector)
        if isinstance(node, Tag):
            snippet = _clean_text(node.get_text(" ", strip=True))
            if snippet and snippet != title:
                return snippet
    return _container_snippet(container, title)


def _container_snippet(container: Tag, title: str) -> str:
    for unwanted in container.select("script, style, h3"):
        unwanted.extract()
    text = _clean_text(container.get_text(" ", strip=True))
    if text.startswith(title):
        text = text[len(title) :].strip()
    return text


def _containers_from_h3(soup: BeautifulSoup) -> list[Tag]:
    containers: list[Tag] = []
    for h3 in soup.find_all("h3"):
        if not isinstance(h3, Tag):
            continue
        container = h3
        for _ in range(4):
            if isinstance(container.parent, Tag):
                container = container.parent
        containers.append(container)
    return containers


def _clean_text(value: str) -> str:
    return " ".join(html.unescape(value).split())


def _is_http_url(value: str) -> bool:
    parsed = urlparse(value)
    return parsed.scheme in {"http", "https"} and bool(parsed.netloc)


def _is_google_internal_result(value: str) -> bool:
    parsed = urlparse(value)
    host = parsed.netloc.lower()
    return host.endswith("google.com") and parsed.path.startswith(("/search", "/preferences"))


def _looks_like_display_url(value: str) -> bool:
    if " " in value:
        return False
    return "." in value and "/" in value or value.startswith(("http://", "https://"))
