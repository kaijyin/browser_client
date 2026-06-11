from __future__ import annotations

import threading
import time

import httpx
import pytest

from browser_client import BrowserClient, FetchError, SearchBlockedError, SearchRequest


def test_sync_search_routes_google_and_baidu_to_separate_clients(
    google_html: str,
    baidu_html: str,
) -> None:
    google_seen: list[str] = []
    direct_seen: list[str] = []

    def google_handler(request: httpx.Request) -> httpx.Response:
        google_seen.append(str(request.url))
        return httpx.Response(200, html=google_html)

    def direct_handler(request: httpx.Request) -> httpx.Response:
        direct_seen.append(str(request.url))
        return httpx.Response(200, html=baidu_html)

    with BrowserClient(
        google_transport=httpx.MockTransport(google_handler),
        direct_transport=httpx.MockTransport(direct_handler),
        retries=0,
    ) as client:
        google = client.search("alpha", engine="google", num=2, language="en")
        baidu = client.search("测试", engine="baidu", num=2)

    assert len(google.results) == 2
    assert len(baidu.results) == 2
    assert google_seen and "www.google.com/xhtml/search" in google_seen[0]
    assert "q=alpha" in google_seen[0]
    assert direct_seen and "www.baidu.com/s" in direct_seen[0]
    assert "wd=%E6%B5%8B%E8%AF%95" in direct_seen[0]


def test_sync_fetch_routes_google_urls_to_google_client() -> None:
    google_seen: list[str] = []
    direct_seen: list[str] = []

    def google_handler(request: httpx.Request) -> httpx.Response:
        google_seen.append(str(request.url))
        return httpx.Response(200, text="google")

    def direct_handler(request: httpx.Request) -> httpx.Response:
        direct_seen.append(str(request.url))
        return httpx.Response(200, text="direct")

    with BrowserClient(
        google_transport=httpx.MockTransport(google_handler),
        direct_transport=httpx.MockTransport(direct_handler),
        retries=0,
    ) as client:
        google = client.fetch("https://www.google.com/")
        baidu = client.fetch("https://www.baidu.com/")

    assert google.text == "google"
    assert baidu.text == "direct"
    assert google_seen == ["https://www.google.com/"]
    assert direct_seen == ["https://www.baidu.com/"]


def test_sync_search_many_preserves_order_and_runs_in_parallel(google_html: str) -> None:
    active = 0
    max_active = 0
    lock = threading.Lock()

    def handler(request: httpx.Request) -> httpx.Response:
        nonlocal active, max_active
        with lock:
            active += 1
            max_active = max(max_active, active)
        time.sleep(0.05)
        with lock:
            active -= 1
        return httpx.Response(200, html=google_html)

    with BrowserClient(
        google_transport=httpx.MockTransport(handler),
        direct_transport=httpx.MockTransport(handler),
        retries=0,
    ) as client:
        responses = client.search_many(["one", "two", "three"], concurrency=3)

    assert [response.query for response in responses] == ["one", "two", "three"]
    assert [response.results[0].title for response in responses] == [
        "Alpha Example",
        "Alpha Example",
        "Alpha Example",
    ]
    assert max_active > 1


def test_sync_fetch_many_can_return_exceptions() -> None:
    def handler(request: httpx.Request) -> httpx.Response:
        if request.url.host == "fail.example":
            return httpx.Response(500, text="boom")
        return httpx.Response(200, text="ok")

    with BrowserClient(
        google_transport=httpx.MockTransport(handler),
        direct_transport=httpx.MockTransport(handler),
        retries=0,
    ) as client:
        responses = client.fetch_many(
            ["https://ok.example/", "https://fail.example/"],
            return_exceptions=True,
        )

    assert responses[0].status_code == 200
    assert isinstance(responses[1], FetchError)


def test_sync_retries_transient_status(google_html: str) -> None:
    attempts = 0

    def handler(request: httpx.Request) -> httpx.Response:
        nonlocal attempts
        attempts += 1
        if attempts == 1:
            return httpx.Response(503, text="temporary")
        return httpx.Response(200, html=google_html)

    with BrowserClient(
        google_transport=httpx.MockTransport(handler),
        direct_transport=httpx.MockTransport(handler),
        retries=1,
        retry_backoff=0,
    ) as client:
        response = client.search("retry", engine="google")

    assert attempts == 2
    assert response.results[0].title == "Alpha Example"


def test_sync_blocked_page_raises(google_blocked_html: str) -> None:
    def handler(request: httpx.Request) -> httpx.Response:
        return httpx.Response(200, html=google_blocked_html)

    with BrowserClient(
        google_transport=httpx.MockTransport(handler),
        direct_transport=httpx.MockTransport(handler),
        retries=0,
    ) as client:
        with pytest.raises(SearchBlockedError):
            client.search("blocked", engine="google")


def test_sync_search_many_accepts_request_objects_and_dicts(
    google_html: str,
    baidu_html: str,
) -> None:
    def handler(request: httpx.Request) -> httpx.Response:
        if request.url.host == "www.baidu.com":
            return httpx.Response(200, html=baidu_html)
        return httpx.Response(200, html=google_html)

    with BrowserClient(
        google_transport=httpx.MockTransport(handler),
        direct_transport=httpx.MockTransport(handler),
        retries=0,
    ) as client:
        responses = client.search_many(
            [
                SearchRequest("google object", engine="google", num=1),
                {"query": "baidu dict", "engine": "baidu", "num": 1},
            ],
            concurrency=2,
        )

    assert responses[0].engine == "google"
    assert responses[1].engine == "baidu"
    assert responses[0].results[0].source == "google"
    assert responses[1].results[0].source == "baidu"


def test_sync_google_search_falls_back_when_static_page_has_no_results(
    google_js_required_html: str,
    google_html: str,
) -> None:
    seen: list[str] = []

    def handler(request: httpx.Request) -> httpx.Response:
        seen.append(str(request.url))
        if "/xhtml/search" in str(request.url):
            return httpx.Response(200, html=google_js_required_html)
        return httpx.Response(200, html=google_html)

    with BrowserClient(
        google_transport=httpx.MockTransport(handler),
        direct_transport=httpx.MockTransport(handler),
        retries=0,
    ) as client:
        response = client.search("fallback", engine="google")

    assert len(response.results) == 2
    assert len(seen) == 2
    assert "/xhtml/search" in seen[0]
    assert "client=ms-opera-mini" in seen[1]
