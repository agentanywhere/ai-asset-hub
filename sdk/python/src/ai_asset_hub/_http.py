"""HTTP transport with exponential-backoff retry for 429 / 5xx responses."""
import time

import httpx


_RETRYABLE_STATUS = frozenset({429, 500, 502, 503, 504})
_DEFAULT_MAX_RETRIES = 3
_DEFAULT_BACKOFF = 1.0  # seconds; actual wait = backoff * 2**attempt
_MAX_WAIT = 60.0


class RetryTransport(httpx.BaseTransport):
    """Wraps a real transport and retries on transient errors.

    Respects the ``Retry-After`` header for 429 responses.
    """

    def __init__(
        self,
        transport: httpx.BaseTransport | None = None,
        max_retries: int = _DEFAULT_MAX_RETRIES,
        backoff_factor: float = _DEFAULT_BACKOFF,
    ) -> None:
        self._inner = transport or httpx.HTTPTransport()
        self._max_retries = max_retries
        self._backoff_factor = backoff_factor

    def handle_request(self, request: httpx.Request) -> httpx.Response:
        for attempt in range(self._max_retries + 1):
            response = self._inner.handle_request(request)
            if response.status_code not in _RETRYABLE_STATUS:
                return response
            if attempt == self._max_retries:
                return response
            wait = min(self._backoff_factor * (2**attempt), _MAX_WAIT)
            if response.status_code == 429:
                retry_after = response.headers.get("Retry-After", "")
                try:
                    wait = min(float(retry_after), _MAX_WAIT)
                except ValueError:
                    pass
            time.sleep(wait)
        return response  # pragma: no cover
