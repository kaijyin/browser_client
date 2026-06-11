from __future__ import annotations

import asyncio

import httpx
import pytest

from browser_client import AsyncBrowserClient, FetchError, SearchBlockedError, SearchRequest


def test_async_search_and_fetch(google_html: str, baidu_html: str) -> None:
    async def run() -> None:
        google_seen: list[str] = []
        direct_seen: list[str] = []

        async def google_handler(request: httpx.Request) -> httpx.Response:
            google_seen.append(str(request.url))
            return httpx.Response(200, html=google_html)

        async def direct_handler(request: httpx.Request) -> httpx.Response:
            direct_seen.append(str(request.url))
            return httpx.Response(200, html=baidu_html)

        async with AsyncBrowserClient(
            google_transport=httpx.MockTransport(google_handler),
            direct_transport=httpx.MockTransport(direct_handler),
            retries=0,
        ) as client:
            google = await client.search("alpha", engine="google", num=2)
            baidu = await client.search("测试", engine="baidu", num=2)
            fetched = await client.fetch("https://www.google.com/")

        assert len(google.results) == 2
        assert len(baidu.results) == 2
        assert fetched.status_code == 200
        assert google_seen[0].startswith("https://www.google.com/xhtml/search")
        assert google_seen[1] == "https://www.google.com/"
        assert direct_seen == [
            "https://www.baidu.com/s?wd=%E6%B5%8B%E8%AF%95&rn=2&pn=0&ie=utf-8"
        ]

    asyncio.run(run())


def test_async_search_many_preserves_order_and_limits_concurrency(
    google_html: str,
) -> None:
    async def run() -> None:
        active = 0
        max_active = 0
        lock = asyncio.Lock()

        async def handler(request: httpx.Request) -> httpx.Response:
            nonlocal active, max_active
            async with lock:
                active += 1
                max_active = max(max_active, active)
            await asyncio.sleep(0.03)
            async with lock:
                active -= 1
            return httpx.Response(200, html=google_html)

        async with AsyncBrowserClient(
            google_transport=httpx.MockTransport(handler),
            direct_transport=httpx.MockTransport(handler),
            retries=0,
        ) as client:
            responses = await client.search_many(
                [
                    SearchRequest("one", engine="google"),
                    SearchRequest("two", engine="google"),
                    SearchRequest("three", engine="google"),
                ],
                concurrency=2,
            )

        assert [response.query for response in responses] == ["one", "two", "three"]
        assert max_active == 2

    asyncio.run(run())


def test_async_fetch_many_can_return_exceptions() -> None:
    async def run() -> None:
        async def handler(request: httpx.Request) -> httpx.Response:
            if request.url.host == "fail.example":
                return httpx.Response(500, text="boom")
            return httpx.Response(200, text="ok")

        async with AsyncBrowserClient(
            google_transport=httpx.MockTransport(handler),
            direct_transport=httpx.MockTransport(handler),
            retries=0,
        ) as client:
            responses = await client.fetch_many(
                ["https://ok.example/", "https://fail.example/"],
                return_exceptions=True,
            )

        assert responses[0].text == "ok"
        assert isinstance(responses[1], FetchError)

    asyncio.run(run())


def test_async_retries_transient_status(google_html: str) -> None:
    async def run() -> None:
        attempts = 0

        async def handler(request: httpx.Request) -> httpx.Response:
            nonlocal attempts
            attempts += 1
            if attempts == 1:
                return httpx.Response(503, text="temporary")
            return httpx.Response(200, html=google_html)

        async with AsyncBrowserClient(
            google_transport=httpx.MockTransport(handler),
            direct_transport=httpx.MockTransport(handler),
            retries=1,
            retry_backoff=0,
        ) as client:
            response = await client.search("retry", engine="google")

        assert attempts == 2
        assert response.results[0].title == "Alpha Example"

    asyncio.run(run())


def test_async_blocked_page_can_be_returned_without_raising(
    google_blocked_html: str,
) -> None:
    async def run() -> None:
        async def handler(request: httpx.Request) -> httpx.Response:
            return httpx.Response(200, html=google_blocked_html)

        async with AsyncBrowserClient(
            google_transport=httpx.MockTransport(handler),
            direct_transport=httpx.MockTransport(handler),
            retries=0,
        ) as client:
            response = await client.search(
                "blocked",
                engine="google",
                raise_on_blocked=False,
                include_html=True,
            )

        assert response.blocked is True
        assert response.blocked_reason == "captcha"
        assert response.html == google_blocked_html
        assert response.results == ()

    asyncio.run(run())


def test_async_blocked_page_raises(baidu_blocked_html: str) -> None:
    async def run() -> None:
        async def handler(request: httpx.Request) -> httpx.Response:
            return httpx.Response(200, html=baidu_blocked_html)

        async with AsyncBrowserClient(
            google_transport=httpx.MockTransport(handler),
            direct_transport=httpx.MockTransport(handler),
            retries=0,
        ) as client:
            with pytest.raises(SearchBlockedError):
                await client.search("blocked", engine="baidu")

    asyncio.run(run())
