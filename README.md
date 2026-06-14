# Browser Client

一个纯 Python 的可直接调用浏览器 client，不启动 Playwright/Chrome。它支持：

- Google 搜索和页面抓取，默认通过 `http://127.0.0.1:7890` 代理访问。
- Baidu 搜索和页面抓取，默认直连访问。
- 同步和异步 API。
- 单次 `search` / `fetch`，以及并行 `search_many` / `fetch_many`。
- Google 搜索优先使用静态 XHTML 搜索页，不需要启动浏览器或执行 JS，并带多策略 fallback。
- 结构化搜索结果、重试、超时、被 CAPTCHA/风控/JS 必需页面拦截时的明确错误。

## 安装依赖

```bash
python -m pip install -e ".[test]"
```

当前环境如果已经有 `httpx`、`beautifulsoup4`、`pytest`，也可以直接运行。

## 同步调用

```python
from browser_client import BrowserClient, SearchRequest

with BrowserClient() as client:
    google = client.search("OpenAI", engine="google", num=5)
    baidu = client.search("OpenAI", engine="baidu", num=5)

    print(google.results[0].title, google.results[0].url)
    print(baidu.results[0].title, baidu.results[0].url)

    pages = client.fetch_many([
        "https://www.google.com/",
        "https://www.baidu.com/",
    ])
    print([page.status_code for page in pages])

    batch = client.search_many([
        SearchRequest("python httpx", engine="google", num=3),
        SearchRequest("python httpx", engine="baidu", num=3),
    ])
```

## 异步调用

```python
import asyncio
from browser_client import AsyncBrowserClient, SearchRequest

async def main():
    async with AsyncBrowserClient() as client:
        responses = await client.search_many([
            SearchRequest("OpenAI", engine="google", num=5),
            SearchRequest("OpenAI", engine="baidu", num=5),
        ])
        print(responses[0].results)

asyncio.run(main())
```

## 代理配置

Google 默认使用：

```python
BrowserClient(google_proxy="http://127.0.0.1:7890")
```

如需关闭或换代理：

```python
BrowserClient(google_proxy=None)
BrowserClient(google_proxy="http://127.0.0.1:1087")
```

Baidu 和普通 URL 默认使用直连 client。`fetch("https://www.google.com/...")` 会自动走 Google client；`fetch("https://www.baidu.com/...")` 会自动走直连 client。

Google 的 `search` 会优先访问 `https://www.google.com/xhtml/search`，并使用适合静态结果页的请求头；如果该路径被限流、返回空结果或要求 JS，会自动尝试备用 Google 搜索路径。`fetch` 不会使用这些搜索专用请求头，只按目标域名选择代理或直连。

## 测试

默认测试全部离线运行：

```bash
python -m pytest
```

可选 live 测试会真实访问 Google/Baidu。Google live 测试需要本地 `127.0.0.1:7890` 代理可用：

```bash
BROWSER_CLIENT_LIVE=1 python -m pytest -m live
```

`alive` 是同一组真实网络可用性测试的别名：

```bash
BROWSER_CLIENT_LIVE=1 python -m pytest -m alive
```
