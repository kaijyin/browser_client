from __future__ import annotations

import sys
from pathlib import Path

if __package__ is None or __package__ == "":
    sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from browser_client import (
    BrowserClient,
    SearchBlockedError,
    SearchRequest,
    SearchResponse,
)

QUERY = "疫情股市影响"
GOOGLE_NUM = 10
BAIDU_NUM = 5


def search_safely(
    client: BrowserClient,
    query: str,
    *,
    engine: str,
    num: int,
) -> SearchResponse | None:
    try:
        return client.search(query, engine=engine, num=num)  # type: ignore[arg-type]
    except SearchBlockedError as exc:
        print(f"\n[{engine}] blocked: {exc}")
        return None


def print_response(response: SearchResponse | None) -> None:
    if response is None:
        return

    print(f"\n[{response.engine}] {response.query}")
    for result in response.results:
        print(f"{result.rank}. {result.title} -> {result.url}")


def main() -> None:
    with BrowserClient() as client:
        google = search_safely(client, QUERY, engine="google", num=GOOGLE_NUM)
        baidu = search_safely(client, QUERY, engine="baidu", num=BAIDU_NUM)

        for response in (google, baidu):
            print_response(response)

        mixed = client.search_many(
            [
                SearchRequest("python httpx", engine="google", num=GOOGLE_NUM),
                SearchRequest("python httpx", engine="baidu", num=BAIDU_NUM),
            ],
            concurrency=2,
            return_exceptions=True,
        )
        print(
            [
                (
                    len(response.results)
                    if isinstance(response, SearchResponse)
                    else type(response).__name__
                )
                for response in mixed
            ]
        )


if __name__ == "__main__":
    main()
