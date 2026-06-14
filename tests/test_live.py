from __future__ import annotations

import asyncio
from urllib.parse import urlparse

import pytest

from browser_client import (
    AsyncBrowserClient,
    BrowserClient,
    FetchResponse,
    SearchRequest,
    SearchResponse,
)


pytestmark = [pytest.mark.live, pytest.mark.alive]

CLIENT_KWARGS = {"retries": 1, "retry_backoff": 0.2}
FETCH_URLS = ["https://www.google.com/", "https://www.baidu.com/"]


def _assert_http_url(url: str) -> None:
    parsed = urlparse(url)
    assert parsed.scheme in {"http", "https"}
    assert parsed.netloc


def _assert_search_response(
    response: SearchResponse,
    *,
    engine: str,
    query: str,
) -> None:
    assert response.engine == engine
    assert response.query == query
    assert response.status_code == 200
    assert response.elapsed_seconds >= 0
    assert response.blocked is False
    assert response.blocked_reason is None
    assert response.results
    assert response.results[0].source == engine
    assert response.results[0].title
    _assert_http_url(response.results[0].url)


def _assert_fetch_response(response: FetchResponse, *, requested_url: str) -> None:
    assert response.url == requested_url
    assert response.status_code == 200
    assert response.elapsed_seconds >= 0
    assert response.content
    assert response.headers
    _assert_http_url(response.final_url)


def test_live_baidu_search_returns_results() -> None:
    with BrowserClient(**CLIENT_KWARGS) as client:
        response = client.search("OpenAI", engine="baidu", num=5)

    _assert_search_response(response, engine="baidu", query="OpenAI")


def test_live_google_search_returns_results_through_default_proxy() -> None:
    with BrowserClient(**CLIENT_KWARGS) as client:
        response = client.search("OpenAI", engine="google", num=5)

    _assert_search_response(response, engine="google", query="OpenAI")


def test_live_fetch_google_and_baidu() -> None:
    with BrowserClient(**CLIENT_KWARGS) as client:
        google = client.fetch("https://www.google.com/")
        baidu = client.fetch("https://www.baidu.com/")

    _assert_fetch_response(google, requested_url="https://www.google.com/")
    _assert_fetch_response(baidu, requested_url="https://www.baidu.com/")


def test_live_search_many_mixed_engines_preserves_order_and_html() -> None:
    requests = [
        SearchRequest("OpenAI", engine="google", num=3),
        SearchRequest("OpenAI", engine="baidu", num=3),
    ]

    with BrowserClient(**CLIENT_KWARGS) as client:
        responses = client.search_many(requests, concurrency=2, include_html=True)

    assert [response.engine for response in responses] == ["google", "baidu"]
    for response, request in zip(responses, requests, strict=True):
        assert isinstance(response, SearchResponse)
        _assert_search_response(response, engine=request.engine, query=request.query)
        assert response.html
        assert "<html" in response.html.lower()


def test_live_fetch_many_google_and_baidu_preserves_order() -> None:
    with BrowserClient(**CLIENT_KWARGS) as client:
        responses = client.fetch_many(FETCH_URLS, concurrency=2)

    assert [response.url for response in responses] == FETCH_URLS
    for response, requested_url in zip(responses, FETCH_URLS, strict=True):
        assert isinstance(response, FetchResponse)
        _assert_fetch_response(response, requested_url=requested_url)


def test_live_async_client_search_many_and_fetch() -> None:
    async def run() -> None:
        requests = [
            SearchRequest("OpenAI", engine="google", num=3),
            SearchRequest("OpenAI", engine="baidu", num=3),
        ]

        async with AsyncBrowserClient(**CLIENT_KWARGS) as client:
            searches = await client.search_many(requests, concurrency=2)
            page = await client.fetch("https://www.baidu.com/")

        assert [response.engine for response in searches] == ["google", "baidu"]
        for response, request in zip(searches, requests, strict=True):
            assert isinstance(response, SearchResponse)
            _assert_search_response(response, engine=request.engine, query=request.query)
        _assert_fetch_response(page, requested_url="https://www.baidu.com/")

    asyncio.run(run())
