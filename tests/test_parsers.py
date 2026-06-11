from browser_client.parsers import (
    clean_baidu_url,
    clean_google_url,
    detect_blocked_page,
    parse_baidu_results,
    parse_google_results,
)


def test_google_parser_extracts_organic_results(google_html: str) -> None:
    results = parse_google_results(google_html)

    assert [result.title for result in results] == ["Alpha Example", "Beta Example"]
    assert results[0].url == "https://example.com/alpha"
    assert results[0].raw_url.startswith("/url?q=")
    assert results[0].snippet == "Alpha snippet with useful details."
    assert results[0].rank == 1
    assert results[1].url == "https://example.org/beta"


def test_google_parser_has_h3_fallback(google_fallback_html: str) -> None:
    results = parse_google_results(google_fallback_html)

    assert len(results) == 1
    assert results[0].title == "Fallback Result"
    assert results[0].url == "https://fallback.example/doc"


def test_google_parser_handles_static_xhtml_results(google_xhtml_html: str) -> None:
    results = parse_google_results(google_xhtml_html)

    assert len(results) == 1
    assert results[0].title == "OpenAI"
    assert results[0].url == "https://openai.com/"
    assert results[0].snippet == "Creating safe AGI that benefits everyone."


def test_baidu_parser_extracts_results_and_prefers_real_urls(baidu_html: str) -> None:
    results = parse_baidu_results(baidu_html)

    assert [result.title for result in results] == ["第一个结果", "第二个结果"]
    assert results[0].url == "https://example.cn/one"
    assert results[0].raw_url == "https://www.baidu.com/link?url=abc"
    assert results[0].snippet == "第一个摘要，包含搜索词。"
    assert results[1].url == "https://example.cn/two"
    assert results[1].rank == 2


def test_url_cleaners() -> None:
    assert (
        clean_google_url("/url?q=https%3A%2F%2Fexample.com%2Fx&sa=U")
        == "https://example.com/x"
    )
    assert clean_google_url("/search?q=x") == "https://www.google.com/search?q=x"
    assert clean_baidu_url("/link?url=abc") == "https://www.baidu.com/link?url=abc"


def test_blocked_detection(
    google_blocked_html: str,
    google_js_required_html: str,
    baidu_blocked_html: str,
) -> None:
    assert detect_blocked_page("google", google_blocked_html) == "captcha"
    assert detect_blocked_page("google", google_js_required_html) == "javascript_required"
    assert detect_blocked_page("baidu", baidu_blocked_html) == "captcha"
    assert detect_blocked_page("google", "<html>ok</html>") is None
