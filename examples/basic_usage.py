from browser_client import BrowserClient, SearchRequest


def main() -> None:
    with BrowserClient() as client:
        google = client.search("OpenAI", engine="google", num=3)
        baidu = client.search("OpenAI", engine="baidu", num=3)

        for response in (google, baidu):
            print(f"\n[{response.engine}] {response.query}")
            for result in response.results:
                print(f"{result.rank}. {result.title} -> {result.url}")

        mixed = client.search_many(
            [
                SearchRequest("python httpx", engine="google", num=3),
                SearchRequest("python httpx", engine="baidu", num=3),
            ],
            concurrency=2,
        )
        print([len(response.results) for response in mixed])


if __name__ == "__main__":
    main()
