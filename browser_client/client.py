"""Synchronous and asynchronous browser clients."""

from __future__ import annotations

import asyncio
import time
from collections.abc import Iterable, Mapping
from concurrent.futures import ThreadPoolExecutor, as_completed
from dataclasses import replace
from typing import Any, NamedTuple, TypeVar
from urllib.parse import urlencode, urlparse

import httpx

from .errors import FetchError, SearchBlockedError, SearchError, UnsupportedEngineError
from .models import FetchResponse, SearchEngine, SearchRequest, SearchResponse
from .parsers import detect_blocked_page, parse_search_results

DEFAULT_GOOGLE_PROXY = "http://127.0.0.1:7890"
DEFAULT_TIMEOUT = 20.0
RETRY_STATUS_CODES = {408, 425, 429, 500, 502, 503, 504}
SUPPORTED_ENGINES = {"google", "baidu"}

DEFAULT_HEADERS = {
    "User-Agent": (
        "Mozilla/5.0 (Windows NT 10.0; Win64; x64) "
        "AppleWebKit/537.36 (KHTML, like Gecko) "
        "Chrome/125.0.0.0 Safari/537.36"
    ),
    "Accept": (
        "text/html,application/xhtml+xml,application/xml;q=0.9,"
        "image/avif,image/webp,image/apng,*/*;q=0.8"
    ),
    "Accept-Language": "zh-CN,zh;q=0.9,en;q=0.8",
    "Cache-Control": "no-cache",
    "Pragma": "no-cache",
}

GOOGLE_STATIC_SEARCH_HEADERS = {
    "User-Agent": (
        "Opera/9.80 (J2ME/MIDP; Opera Mini/9.80 "
        "(S60; SymbOS; Opera Mobi/23.348; U; en) "
        "Presto/2.5.25 Version/10.54"
    ),
    "Accept": "text/html,application/xhtml+xml,application/xml;q=0.9,*/*;q=0.8",
    "Accept-Language": "zh-CN,zh;q=0.9,en;q=0.8",
}

T = TypeVar("T")


class _SearchAttempt(NamedTuple):
    url: str
    headers: Mapping[str, str] | None = None


class AsyncBrowserClient:
    """Async direct-call browser client.

    Google requests use the google client, which defaults to the local proxy.
    Baidu and non-Google requests use the direct client.
    """

    def __init__(
        self,
        *,
        google_proxy: str | None = DEFAULT_GOOGLE_PROXY,
        timeout: float | httpx.Timeout = DEFAULT_TIMEOUT,
        headers: Mapping[str, str] | None = None,
        follow_redirects: bool = True,
        trust_env: bool = False,
        retries: int = 2,
        retry_backoff: float = 0.35,
        max_connections: int = 20,
        max_keepalive_connections: int = 10,
        google_search_headers: Mapping[str, str] | None = None,
        google_transport: httpx.AsyncBaseTransport | None = None,
        direct_transport: httpx.AsyncBaseTransport | None = None,
    ) -> None:
        self.google_proxy = google_proxy
        self.retries = max(0, retries)
        self.retry_backoff = max(0.0, retry_backoff)
        self._google_search_headers = {
            **GOOGLE_STATIC_SEARCH_HEADERS,
            **dict(google_search_headers or {}),
        }
        self._closed = False
        merged_headers = {**DEFAULT_HEADERS, **dict(headers or {})}
        limits = httpx.Limits(
            max_connections=max_connections,
            max_keepalive_connections=max_keepalive_connections,
        )

        self._google_client = httpx.AsyncClient(
            headers=merged_headers,
            timeout=timeout,
            follow_redirects=follow_redirects,
            trust_env=trust_env,
            limits=limits,
            proxy=None if google_transport is not None else google_proxy,
            transport=google_transport,
        )
        self._direct_client = httpx.AsyncClient(
            headers=merged_headers,
            timeout=timeout,
            follow_redirects=follow_redirects,
            trust_env=trust_env,
            limits=limits,
            transport=direct_transport,
        )

    async def __aenter__(self) -> "AsyncBrowserClient":
        return self

    async def __aexit__(self, exc_type: object, exc: object, tb: object) -> None:
        await self.aclose()

    async def aclose(self) -> None:
        if self._closed:
            return
        self._closed = True
        await self._google_client.aclose()
        await self._direct_client.aclose()

    async def search(
        self,
        query: str,
        *,
        engine: SearchEngine = "google",
        num: int = 10,
        start: int = 0,
        language: str | None = None,
        region: str | None = None,
        safe: str | None = None,
        extra_params: Mapping[str, str | int | float | bool] | None = None,
        include_html: bool = False,
        raise_for_status: bool = True,
        raise_on_blocked: bool = True,
    ) -> SearchResponse:
        request = SearchRequest(
            query=query,
            engine=engine,
            num=num,
            start=start,
            language=language,
            region=region,
            safe=safe,
            extra_params=extra_params,
            include_html=include_html,
        )
        return await self._search_request(
            request,
            raise_for_status=raise_for_status,
            raise_on_blocked=raise_on_blocked,
        )

    async def search_many(
        self,
        requests: Iterable[str | SearchRequest | Mapping[str, Any]],
        *,
        engine: SearchEngine = "google",
        num: int = 10,
        concurrency: int = 5,
        include_html: bool = False,
        return_exceptions: bool = False,
        raise_for_status: bool = True,
        raise_on_blocked: bool = True,
    ) -> list[SearchResponse | Exception]:
        normalized = [
            _coerce_search_request(item, engine=engine, num=num, include_html=include_html)
            for item in requests
        ]
        return await _async_map_limited(
            normalized,
            concurrency=concurrency,
            return_exceptions=return_exceptions,
            func=lambda request: self._search_request(
                request,
                raise_for_status=raise_for_status,
                raise_on_blocked=raise_on_blocked,
            ),
        )

    async def fetch(
        self,
        url: str,
        *,
        method: str = "GET",
        params: Mapping[str, str | int | float | bool] | None = None,
        headers: Mapping[str, str] | None = None,
        content: bytes | str | None = None,
        data: Any = None,
        json: Any = None,
        timeout: float | httpx.Timeout | None = None,
        raise_for_status: bool = True,
    ) -> FetchResponse:
        client = self._client_for_url(url)
        start = time.perf_counter()
        try:
            response = await self._request_with_retries(
                client,
                method,
                url,
                params=params,
                headers=headers,
                content=content,
                data=data,
                json=json,
                timeout=timeout,
            )
            if raise_for_status:
                response.raise_for_status()
        except httpx.HTTPError as exc:
            raise FetchError(f"Fetch failed for {url!r}: {exc}") from exc

        return _fetch_response(url, response, time.perf_counter() - start)

    async def fetch_many(
        self,
        urls: Iterable[str],
        *,
        method: str = "GET",
        concurrency: int = 10,
        return_exceptions: bool = False,
        raise_for_status: bool = True,
        **kwargs: Any,
    ) -> list[FetchResponse | Exception]:
        return await _async_map_limited(
            list(urls),
            concurrency=concurrency,
            return_exceptions=return_exceptions,
            func=lambda url: self.fetch(
                url,
                method=method,
                raise_for_status=raise_for_status,
                **kwargs,
            ),
        )

    async def _search_request(
        self,
        request: SearchRequest,
        *,
        raise_for_status: bool,
        raise_on_blocked: bool,
    ) -> SearchResponse:
        _validate_search_request(request)
        client = self._client_for_engine(request.engine)
        start = time.perf_counter()
        last_response: httpx.Response | None = None
        last_body = ""
        last_blocked_reason: str | None = None
        last_error: httpx.HTTPError | None = None

        attempts = _build_search_attempts(
            request,
            google_search_headers=self._google_search_headers,
        )
        for index, attempt in enumerate(attempts):
            try:
                response = await self._request_with_retries(
                    client,
                    "GET",
                    attempt.url,
                    headers=attempt.headers,
                )
            except httpx.HTTPError as exc:
                last_error = exc
                if index < len(attempts) - 1:
                    continue
                raise SearchError(
                    f"{request.engine} search failed for query {request.query!r}: {exc}"
                ) from exc

            last_response = response
            last_body = response.text
            last_blocked_reason = detect_blocked_page(request.engine, last_body)
            results = (
                ()
                if last_blocked_reason
                else parse_search_results(request.engine, last_body)
            )

            should_try_next = (
                request.engine == "google"
                and index < len(attempts) - 1
                and (response.is_error or last_blocked_reason is not None or not results)
            )
            if should_try_next:
                continue

            if response.is_error and raise_for_status:
                try:
                    response.raise_for_status()
                except httpx.HTTPError as exc:
                    raise SearchError(
                        f"{request.engine} search failed for query {request.query!r}: {exc}"
                    ) from exc

            if last_blocked_reason and raise_on_blocked:
                raise SearchBlockedError(
                    f"{request.engine} returned a {last_blocked_reason} page "
                    f"for query {request.query!r}"
                )

            return SearchResponse(
                engine=request.engine,
                query=request.query,
                url=str(response.url),
                results=results,
                status_code=response.status_code,
                elapsed_seconds=time.perf_counter() - start,
                blocked=last_blocked_reason is not None,
                blocked_reason=last_blocked_reason,
                html=last_body if request.include_html else None,
            )

        if last_response is not None:
            if last_response.is_error and raise_for_status:
                try:
                    last_response.raise_for_status()
                except httpx.HTTPError as exc:
                    raise SearchError(
                        f"{request.engine} search failed for query {request.query!r}: {exc}"
                    ) from exc
            if last_blocked_reason and raise_on_blocked:
                raise SearchBlockedError(
                    f"{request.engine} returned a {last_blocked_reason} page "
                    f"for query {request.query!r}"
                )
            return SearchResponse(
                engine=request.engine,
                query=request.query,
                url=str(last_response.url),
                results=(),
                status_code=last_response.status_code,
                elapsed_seconds=time.perf_counter() - start,
                blocked=last_blocked_reason is not None,
                blocked_reason=last_blocked_reason,
                html=last_body if request.include_html else None,
            )
        if last_error is not None:
            raise SearchError(
                f"{request.engine} search failed for query {request.query!r}: {last_error}"
            ) from last_error
        raise RuntimeError("unreachable search state")

    async def _request_with_retries(
        self,
        client: httpx.AsyncClient,
        method: str,
        url: str,
        **kwargs: Any,
    ) -> httpx.Response:
        last_error: httpx.HTTPError | None = None
        for attempt in range(self.retries + 1):
            try:
                response = await client.request(method, url, **kwargs)
                if response.status_code not in RETRY_STATUS_CODES or attempt >= self.retries:
                    return response
            except (httpx.TimeoutException, httpx.NetworkError, httpx.ProxyError) as exc:
                last_error = exc
                if attempt >= self.retries:
                    raise

            if self.retry_backoff:
                await asyncio.sleep(self.retry_backoff * (2**attempt))

        if last_error is not None:
            raise last_error
        raise RuntimeError("unreachable retry state")

    def _client_for_engine(self, engine: SearchEngine) -> httpx.AsyncClient:
        if engine == "google":
            return self._google_client
        if engine == "baidu":
            return self._direct_client
        raise UnsupportedEngineError(f"Unsupported search engine: {engine!r}")

    def _client_for_url(self, url: str) -> httpx.AsyncClient:
        return self._google_client if _is_google_url(url) else self._direct_client


class BrowserClient:
    """Synchronous direct-call browser client."""

    def __init__(
        self,
        *,
        google_proxy: str | None = DEFAULT_GOOGLE_PROXY,
        timeout: float | httpx.Timeout = DEFAULT_TIMEOUT,
        headers: Mapping[str, str] | None = None,
        follow_redirects: bool = True,
        trust_env: bool = False,
        retries: int = 2,
        retry_backoff: float = 0.35,
        max_connections: int = 20,
        max_keepalive_connections: int = 10,
        google_search_headers: Mapping[str, str] | None = None,
        google_transport: httpx.BaseTransport | None = None,
        direct_transport: httpx.BaseTransport | None = None,
    ) -> None:
        self.google_proxy = google_proxy
        self.retries = max(0, retries)
        self.retry_backoff = max(0.0, retry_backoff)
        self._google_search_headers = {
            **GOOGLE_STATIC_SEARCH_HEADERS,
            **dict(google_search_headers or {}),
        }
        self._closed = False
        merged_headers = {**DEFAULT_HEADERS, **dict(headers or {})}
        limits = httpx.Limits(
            max_connections=max_connections,
            max_keepalive_connections=max_keepalive_connections,
        )
        self._google_client = httpx.Client(
            headers=merged_headers,
            timeout=timeout,
            follow_redirects=follow_redirects,
            trust_env=trust_env,
            limits=limits,
            proxy=None if google_transport is not None else google_proxy,
            transport=google_transport,
        )
        self._direct_client = httpx.Client(
            headers=merged_headers,
            timeout=timeout,
            follow_redirects=follow_redirects,
            trust_env=trust_env,
            limits=limits,
            transport=direct_transport,
        )

    def __enter__(self) -> "BrowserClient":
        return self

    def __exit__(self, exc_type: object, exc: object, tb: object) -> None:
        self.close()

    def close(self) -> None:
        if self._closed:
            return
        self._closed = True
        self._google_client.close()
        self._direct_client.close()

    def search(
        self,
        query: str,
        *,
        engine: SearchEngine = "google",
        num: int = 10,
        start: int = 0,
        language: str | None = None,
        region: str | None = None,
        safe: str | None = None,
        extra_params: Mapping[str, str | int | float | bool] | None = None,
        include_html: bool = False,
        raise_for_status: bool = True,
        raise_on_blocked: bool = True,
    ) -> SearchResponse:
        request = SearchRequest(
            query=query,
            engine=engine,
            num=num,
            start=start,
            language=language,
            region=region,
            safe=safe,
            extra_params=extra_params,
            include_html=include_html,
        )
        return self._search_request(
            request,
            raise_for_status=raise_for_status,
            raise_on_blocked=raise_on_blocked,
        )

    def search_many(
        self,
        requests: Iterable[str | SearchRequest | Mapping[str, Any]],
        *,
        engine: SearchEngine = "google",
        num: int = 10,
        concurrency: int = 5,
        include_html: bool = False,
        return_exceptions: bool = False,
        raise_for_status: bool = True,
        raise_on_blocked: bool = True,
    ) -> list[SearchResponse | Exception]:
        normalized = [
            _coerce_search_request(item, engine=engine, num=num, include_html=include_html)
            for item in requests
        ]
        return _thread_map_limited(
            normalized,
            concurrency=concurrency,
            return_exceptions=return_exceptions,
            func=lambda request: self._search_request(
                request,
                raise_for_status=raise_for_status,
                raise_on_blocked=raise_on_blocked,
            ),
        )

    def fetch(
        self,
        url: str,
        *,
        method: str = "GET",
        params: Mapping[str, str | int | float | bool] | None = None,
        headers: Mapping[str, str] | None = None,
        content: bytes | str | None = None,
        data: Any = None,
        json: Any = None,
        timeout: float | httpx.Timeout | None = None,
        raise_for_status: bool = True,
    ) -> FetchResponse:
        client = self._client_for_url(url)
        start = time.perf_counter()
        try:
            response = self._request_with_retries(
                client,
                method,
                url,
                params=params,
                headers=headers,
                content=content,
                data=data,
                json=json,
                timeout=timeout,
            )
            if raise_for_status:
                response.raise_for_status()
        except httpx.HTTPError as exc:
            raise FetchError(f"Fetch failed for {url!r}: {exc}") from exc

        return _fetch_response(url, response, time.perf_counter() - start)

    def fetch_many(
        self,
        urls: Iterable[str],
        *,
        method: str = "GET",
        concurrency: int = 10,
        return_exceptions: bool = False,
        raise_for_status: bool = True,
        **kwargs: Any,
    ) -> list[FetchResponse | Exception]:
        return _thread_map_limited(
            list(urls),
            concurrency=concurrency,
            return_exceptions=return_exceptions,
            func=lambda url: self.fetch(
                url,
                method=method,
                raise_for_status=raise_for_status,
                **kwargs,
            ),
        )

    def _search_request(
        self,
        request: SearchRequest,
        *,
        raise_for_status: bool,
        raise_on_blocked: bool,
    ) -> SearchResponse:
        _validate_search_request(request)
        client = self._client_for_engine(request.engine)
        start = time.perf_counter()
        last_response: httpx.Response | None = None
        last_body = ""
        last_blocked_reason: str | None = None
        last_error: httpx.HTTPError | None = None

        attempts = _build_search_attempts(
            request,
            google_search_headers=self._google_search_headers,
        )
        for index, attempt in enumerate(attempts):
            try:
                response = self._request_with_retries(
                    client,
                    "GET",
                    attempt.url,
                    headers=attempt.headers,
                )
            except httpx.HTTPError as exc:
                last_error = exc
                if index < len(attempts) - 1:
                    continue
                raise SearchError(
                    f"{request.engine} search failed for query {request.query!r}: {exc}"
                ) from exc

            last_response = response
            last_body = response.text
            last_blocked_reason = detect_blocked_page(request.engine, last_body)
            results = (
                ()
                if last_blocked_reason
                else parse_search_results(request.engine, last_body)
            )

            should_try_next = (
                request.engine == "google"
                and index < len(attempts) - 1
                and (response.is_error or last_blocked_reason is not None or not results)
            )
            if should_try_next:
                continue

            if response.is_error and raise_for_status:
                try:
                    response.raise_for_status()
                except httpx.HTTPError as exc:
                    raise SearchError(
                        f"{request.engine} search failed for query {request.query!r}: {exc}"
                    ) from exc

            if last_blocked_reason and raise_on_blocked:
                raise SearchBlockedError(
                    f"{request.engine} returned a {last_blocked_reason} page "
                    f"for query {request.query!r}"
                )

            return SearchResponse(
                engine=request.engine,
                query=request.query,
                url=str(response.url),
                results=results,
                status_code=response.status_code,
                elapsed_seconds=time.perf_counter() - start,
                blocked=last_blocked_reason is not None,
                blocked_reason=last_blocked_reason,
                html=last_body if request.include_html else None,
            )

        if last_response is not None:
            if last_response.is_error and raise_for_status:
                try:
                    last_response.raise_for_status()
                except httpx.HTTPError as exc:
                    raise SearchError(
                        f"{request.engine} search failed for query {request.query!r}: {exc}"
                    ) from exc
            if last_blocked_reason and raise_on_blocked:
                raise SearchBlockedError(
                    f"{request.engine} returned a {last_blocked_reason} page "
                    f"for query {request.query!r}"
                )
            return SearchResponse(
                engine=request.engine,
                query=request.query,
                url=str(last_response.url),
                results=(),
                status_code=last_response.status_code,
                elapsed_seconds=time.perf_counter() - start,
                blocked=last_blocked_reason is not None,
                blocked_reason=last_blocked_reason,
                html=last_body if request.include_html else None,
            )
        if last_error is not None:
            raise SearchError(
                f"{request.engine} search failed for query {request.query!r}: {last_error}"
            ) from last_error
        raise RuntimeError("unreachable search state")

    def _request_with_retries(
        self,
        client: httpx.Client,
        method: str,
        url: str,
        **kwargs: Any,
    ) -> httpx.Response:
        last_error: httpx.HTTPError | None = None
        for attempt in range(self.retries + 1):
            try:
                response = client.request(method, url, **kwargs)
                if response.status_code not in RETRY_STATUS_CODES or attempt >= self.retries:
                    return response
            except (httpx.TimeoutException, httpx.NetworkError, httpx.ProxyError) as exc:
                last_error = exc
                if attempt >= self.retries:
                    raise

            if self.retry_backoff:
                time.sleep(self.retry_backoff * (2**attempt))

        if last_error is not None:
            raise last_error
        raise RuntimeError("unreachable retry state")

    def _client_for_engine(self, engine: SearchEngine) -> httpx.Client:
        if engine == "google":
            return self._google_client
        if engine == "baidu":
            return self._direct_client
        raise UnsupportedEngineError(f"Unsupported search engine: {engine!r}")

    def _client_for_url(self, url: str) -> httpx.Client:
        return self._google_client if _is_google_url(url) else self._direct_client


def _build_search_attempts(
    request: SearchRequest,
    *,
    google_search_headers: Mapping[str, str],
) -> list[_SearchAttempt]:
    if request.engine == "google":
        opera_request = replace(
            request,
            extra_params={**dict(request.extra_params or {}), "client": "ms-opera-mini"},
        )
        return [
            _SearchAttempt(
                _build_search_url(request, google_endpoint="https://www.google.com/xhtml/search"),
                google_search_headers,
            ),
            _SearchAttempt(
                _build_search_url(
                    opera_request,
                    google_endpoint="https://www.google.com/search",
                ),
                google_search_headers,
            ),
            _SearchAttempt(_build_search_url(request), None),
        ]
    return [_SearchAttempt(_build_search_url(request), None)]


def _build_search_url(
    request: SearchRequest,
    *,
    google_endpoint: str = "https://www.google.com/search",
) -> str:
    if request.engine == "google":
        params: dict[str, str | int | float | bool] = {
            "q": request.query,
            "num": request.num,
            "start": request.start,
            "pws": "0",
        }
        if request.language:
            params["hl"] = request.language
        if request.region:
            params["gl"] = request.region
        if request.safe:
            params["safe"] = request.safe
        endpoint = google_endpoint
    elif request.engine == "baidu":
        params = {
            "wd": request.query,
            "rn": request.num,
            "pn": request.start,
            "ie": "utf-8",
        }
        if request.language:
            params["ie"] = request.language
        endpoint = "https://www.baidu.com/s"
    else:
        raise UnsupportedEngineError(f"Unsupported search engine: {request.engine!r}")

    if request.extra_params:
        params.update(request.extra_params)
    return f"{endpoint}?{urlencode(params, doseq=True)}"


def _validate_search_request(request: SearchRequest) -> None:
    if request.engine not in SUPPORTED_ENGINES:
        raise UnsupportedEngineError(f"Unsupported search engine: {request.engine!r}")
    if not request.query or not request.query.strip():
        raise ValueError("query must not be empty")
    if request.num < 1:
        raise ValueError("num must be >= 1")
    if request.start < 0:
        raise ValueError("start must be >= 0")


def _coerce_search_request(
    item: str | SearchRequest | Mapping[str, Any],
    *,
    engine: SearchEngine,
    num: int,
    include_html: bool,
) -> SearchRequest:
    if isinstance(item, SearchRequest):
        if include_html and not item.include_html:
            return replace(item, include_html=True)
        return item
    if isinstance(item, str):
        return SearchRequest(query=item, engine=engine, num=num, include_html=include_html)
    if isinstance(item, Mapping):
        data = dict(item)
        data.setdefault("engine", engine)
        data.setdefault("num", num)
        data.setdefault("include_html", include_html)
        return SearchRequest(**data)
    raise TypeError(f"Unsupported search request: {item!r}")


async def _async_map_limited(
    items: list[T],
    *,
    concurrency: int,
    return_exceptions: bool,
    func: Any,
) -> list[Any]:
    if concurrency < 1:
        raise ValueError("concurrency must be >= 1")
    semaphore = asyncio.Semaphore(concurrency)
    results: list[Any] = [None] * len(items)

    async def run_one(index: int, item: T) -> None:
        async with semaphore:
            try:
                results[index] = await func(item)
            except Exception as exc:
                if not return_exceptions:
                    raise
                results[index] = exc

    await asyncio.gather(*(run_one(index, item) for index, item in enumerate(items)))
    return results


def _thread_map_limited(
    items: list[T],
    *,
    concurrency: int,
    return_exceptions: bool,
    func: Any,
) -> list[Any]:
    if concurrency < 1:
        raise ValueError("concurrency must be >= 1")
    if not items:
        return []

    results: list[Any] = [None] * len(items)
    workers = min(concurrency, len(items))
    with ThreadPoolExecutor(max_workers=workers) as executor:
        future_to_index = {
            executor.submit(func, item): index for index, item in enumerate(items)
        }
        for future in as_completed(future_to_index):
            index = future_to_index[future]
            try:
                results[index] = future.result()
            except Exception as exc:
                if not return_exceptions:
                    for pending in future_to_index:
                        pending.cancel()
                    raise
                results[index] = exc
    return results


def _fetch_response(url: str, response: httpx.Response, elapsed: float) -> FetchResponse:
    return FetchResponse(
        url=url,
        final_url=str(response.url),
        status_code=response.status_code,
        headers=dict(response.headers),
        content=response.content,
        elapsed_seconds=elapsed,
        encoding=response.encoding,
        history=tuple(str(item.url) for item in response.history),
    )


def _is_google_url(url: str) -> bool:
    host = urlparse(url).hostname or ""
    return host == "google.com" or host.endswith(".google.com")
