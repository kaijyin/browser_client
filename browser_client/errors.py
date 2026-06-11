"""Exception types raised by browser_client."""


class BrowserClientError(RuntimeError):
    """Base error for browser client failures."""


class UnsupportedEngineError(BrowserClientError, ValueError):
    """Raised when a search engine is not supported."""


class SearchError(BrowserClientError):
    """Raised when a search request fails."""


class SearchBlockedError(SearchError):
    """Raised when a search engine returns a CAPTCHA, consent, or anti-bot page."""


class FetchError(BrowserClientError):
    """Raised when a fetch request fails."""
