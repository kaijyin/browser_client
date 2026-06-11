import httpx
import pytest

from browser_client import BrowserClient, UnsupportedEngineError


def test_invalid_engine_raises() -> None:
    with BrowserClient(
        google_transport=httpx.MockTransport(lambda request: httpx.Response(200)),
        direct_transport=httpx.MockTransport(lambda request: httpx.Response(200)),
    ) as client:
        with pytest.raises(UnsupportedEngineError):
            client.search("x", engine="duckduckgo")  # type: ignore[arg-type]


def test_invalid_search_args_raise() -> None:
    with BrowserClient(
        google_transport=httpx.MockTransport(lambda request: httpx.Response(200)),
        direct_transport=httpx.MockTransport(lambda request: httpx.Response(200)),
    ) as client:
        with pytest.raises(ValueError, match="query"):
            client.search("", engine="google")
        with pytest.raises(ValueError, match="num"):
            client.search("x", engine="google", num=0)
        with pytest.raises(ValueError, match="start"):
            client.search("x", engine="google", start=-1)


def test_parallel_concurrency_must_be_positive() -> None:
    with BrowserClient(
        google_transport=httpx.MockTransport(lambda request: httpx.Response(200)),
        direct_transport=httpx.MockTransport(lambda request: httpx.Response(200)),
    ) as client:
        with pytest.raises(ValueError, match="concurrency"):
            client.search_many(["x"], concurrency=0)
        with pytest.raises(ValueError, match="concurrency"):
            client.fetch_many(["https://example.com"], concurrency=0)
