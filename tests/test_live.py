import pytest

from browser_client import BrowserClient


@pytest.mark.live
def test_live_baidu_search_returns_results() -> None:
    with BrowserClient(retries=1, retry_backoff=0.2) as client:
        response = client.search("OpenAI", engine="baidu", num=5)

    assert response.status_code == 200
    assert response.results
    assert response.results[0].title
    assert response.results[0].url.startswith(("http://", "https://"))


@pytest.mark.live
def test_live_google_search_returns_results_through_default_proxy() -> None:
    with BrowserClient(retries=1, retry_backoff=0.2) as client:
        response = client.search("OpenAI", engine="google", num=5)

    assert response.status_code == 200
    assert response.results
    assert response.results[0].title
    assert response.results[0].url.startswith(("http://", "https://"))


@pytest.mark.live
def test_live_fetch_google_and_baidu() -> None:
    with BrowserClient(retries=1, retry_backoff=0.2) as client:
        google = client.fetch("https://www.google.com/")
        baidu = client.fetch("https://www.baidu.com/")

    assert google.status_code == 200
    assert baidu.status_code == 200
