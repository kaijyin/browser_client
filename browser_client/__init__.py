"""Direct-call search/fetch client for Google and Baidu."""

from .client import AsyncBrowserClient, BrowserClient
from .errors import (
    BrowserClientError,
    FetchError,
    SearchBlockedError,
    SearchError,
    UnsupportedEngineError,
)
from .models import FetchResponse, SearchEngine, SearchRequest, SearchResponse, SearchResult

__all__ = [
    "AsyncBrowserClient",
    "BrowserClient",
    "BrowserClientError",
    "FetchError",
    "FetchResponse",
    "SearchBlockedError",
    "SearchEngine",
    "SearchError",
    "SearchRequest",
    "SearchResponse",
    "SearchResult",
    "UnsupportedEngineError",
]
