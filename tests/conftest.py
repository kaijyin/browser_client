from __future__ import annotations

import os

import pytest


GOOGLE_HTML = """
<!doctype html>
<html>
  <body>
    <div id="search">
      <div class="g">
        <div>
          <a href="/url?q=https%3A%2F%2Fexample.com%2Falpha&sa=U">
            <h3>Alpha Example</h3>
          </a>
          <div class="VwiC3b">Alpha snippet with useful details.</div>
        </div>
      </div>
      <div class="g">
        <div>
          <a href="https://example.org/beta">
            <h3>Beta Example</h3>
          </a>
          <div class="IsZvec">Beta snippet.</div>
        </div>
      </div>
    </div>
  </body>
</html>
"""


GOOGLE_FALLBACK_HTML = """
<html>
  <body>
    <section>
      <div>
        <span>
          <a href="/url?q=https%3A%2F%2Ffallback.example%2Fdoc">
            <h3>Fallback Result</h3>
          </a>
        </span>
      </div>
    </section>
  </body>
</html>
"""


GOOGLE_BLOCKED_HTML = """
<html><body>Our systems have detected unusual traffic from your computer network.</body></html>
"""


GOOGLE_JS_REQUIRED_HTML = """
<html>
  <body>
    <noscript><meta content="0;url=/httpservice/retry/enablejs" http-equiv="refresh"></noscript>
    <div>If you're having trouble accessing Google Search, please click here.</div>
  </body>
</html>
"""


GOOGLE_XHTML_HTML = """
<!doctype html>
<html>
  <body>
    <div class="Gx5Zad">
      <div>
        <a href="/url?q=https%3A%2F%2Fopenai.com%2F&sa=U">
          <h3 class="zBAuLc">OpenAI</h3>
        </a>
        <div class="BNeawe UPmit AP7Wnd">openai.com</div>
        <div class="BNeawe s3v9rd AP7Wnd">Creating safe AGI that benefits everyone.</div>
      </div>
    </div>
  </body>
</html>
"""


BAIDU_HTML = """
<!doctype html>
<html>
  <body>
    <div id="content_left">
      <div class="result c-container" mu="https://example.cn/one">
        <h3 class="t"><a href="https://www.baidu.com/link?url=abc">第一个结果</a></h3>
        <div class="c-abstract">第一个摘要，包含搜索词。</div>
      </div>
      <div class="result c-container" data-tools='{"title":"second","url":"https://example.cn/two"}'>
        <h3 class="t"><a href="/link?url=def">第二个结果</a></h3>
        <div class="c-span-last">第二个摘要。</div>
      </div>
    </div>
  </body>
</html>
"""


BAIDU_BLOCKED_HTML = """
<html><body>百度安全验证 请输入验证码</body></html>
"""


@pytest.fixture
def google_html() -> str:
    return GOOGLE_HTML


@pytest.fixture
def google_fallback_html() -> str:
    return GOOGLE_FALLBACK_HTML


@pytest.fixture
def google_blocked_html() -> str:
    return GOOGLE_BLOCKED_HTML


@pytest.fixture
def google_js_required_html() -> str:
    return GOOGLE_JS_REQUIRED_HTML


@pytest.fixture
def google_xhtml_html() -> str:
    return GOOGLE_XHTML_HTML


@pytest.fixture
def baidu_html() -> str:
    return BAIDU_HTML


@pytest.fixture
def baidu_blocked_html() -> str:
    return BAIDU_BLOCKED_HTML


def pytest_runtest_setup(item: pytest.Item) -> None:
    if (
        "live" in item.keywords or "alive" in item.keywords
    ) and os.getenv("BROWSER_CLIENT_LIVE") != "1":
        pytest.skip("set BROWSER_CLIENT_LIVE=1 to run live/alive network tests")
