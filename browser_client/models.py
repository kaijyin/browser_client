"""Public data models for browser_client."""

from __future__ import annotations

from dataclasses import dataclass, field
from typing import Any, Literal, Mapping

SearchEngine = Literal["google", "baidu"]


@dataclass(frozen=True, slots=True)
class SearchRequest:
    """A single search request used by search_many."""

    query: str
    engine: SearchEngine = "google"
    num: int = 10
    start: int = 0
    language: str | None = None
    region: str | None = None
    safe: str | None = None
    extra_params: Mapping[str, str | int | float | bool] | None = None
    include_html: bool = False


@dataclass(frozen=True, slots=True)
class SearchResult:
    """A normalized organic search result."""

    title: str
    url: str
    snippet: str = ""
    rank: int = 0
    source: str = ""
    raw_url: str | None = None

    def to_dict(self) -> dict[str, Any]:
        return {
            "rank": self.rank,
            "title": self.title,
            "url": self.url,
            "snippet": self.snippet,
            "source": self.source,
            "raw_url": self.raw_url,
        }


@dataclass(frozen=True, slots=True)
class SearchResponse:
    """Response returned by search and search_many."""

    engine: SearchEngine
    query: str
    url: str
    results: tuple[SearchResult, ...]
    status_code: int
    elapsed_seconds: float
    blocked: bool = False
    blocked_reason: str | None = None
    html: str | None = None

    def to_dict(self) -> dict[str, Any]:
        return {
            "engine": self.engine,
            "query": self.query,
            "url": self.url,
            "status_code": self.status_code,
            "elapsed_seconds": self.elapsed_seconds,
            "blocked": self.blocked,
            "blocked_reason": self.blocked_reason,
            "results": [result.to_dict() for result in self.results],
            "html": self.html,
        }


@dataclass(frozen=True, slots=True)
class FetchResponse:
    """Response returned by fetch and fetch_many."""

    url: str
    final_url: str
    status_code: int
    headers: Mapping[str, str]
    content: bytes
    elapsed_seconds: float
    encoding: str | None = None
    history: tuple[str, ...] = field(default_factory=tuple)

    @property
    def text(self) -> str:
        encoding = self.encoding or "utf-8"
        return self.content.decode(encoding, errors="replace")

    def to_dict(self, include_content: bool = False) -> dict[str, Any]:
        data: dict[str, Any] = {
            "url": self.url,
            "final_url": self.final_url,
            "status_code": self.status_code,
            "headers": dict(self.headers),
            "elapsed_seconds": self.elapsed_seconds,
            "encoding": self.encoding,
            "history": list(self.history),
        }
        if include_content:
            data["text"] = self.text
        return data
