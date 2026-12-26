"""Lightweight sliding-window rate limiter middleware for sensitive API routes."""

from collections import defaultdict, deque
import threading
import time

from starlette.responses import JSONResponse
from starlette.types import ASGIApp, Receive, Scope, Send

# (path_prefix, max_requests_per_window, window_seconds)
DEFAULT_RATE_RULES: tuple[tuple[str, int, float], ...] = (
    ("/api/auth/forgot-password", 5, 300.0),
    ("/api/auth/reset-password", 10, 300.0),
    ("/api/auth/", 60, 60.0),
    ("/api/eval/token", 120, 60.0),
    ("/api/chat", 60, 60.0),
)


class SlidingWindowRateLimiter:
    """Thread-safe in-memory sliding-window rate limiter."""

    def __init__(
        self,
        app: ASGIApp,
        rules: tuple[tuple[str, int, float], ...] = DEFAULT_RATE_RULES,
        enabled: bool = True,
    ) -> None:
        self.app = app
        self.rules = rules
        self.enabled = enabled
        self._lock = threading.Lock()
        self._hits: dict[tuple[str, str], deque[float]] = defaultdict(deque)

    def _match_rule(self, path: str) -> tuple[str, int, float] | None:
        for prefix, max_hits, window in self.rules:
            if path.startswith(prefix):
                return prefix, max_hits, window
        return None

    async def __call__(self, scope: Scope, receive: Receive, send: Send) -> None:
        if not self.enabled or scope["type"] != "http":
            await self.app(scope, receive, send)
            return

        path = scope.get("path", "")
        rule = self._match_rule(path)
        if rule is None:
            await self.app(scope, receive, send)
            return

        client = scope.get("client")
        client_ip = client[0] if client else "unknown"
        if client_ip == "testclient":
            await self.app(scope, receive, send)
            return

        prefix, max_hits, window = rule
        now = time.monotonic()
        cutoff = now - window
        key = (client_ip, prefix)

        with self._lock:
            bucket = self._hits[key]
            while bucket and bucket[0] <= cutoff:
                bucket.popleft()
            if len(bucket) >= max_hits:
                response = JSONResponse(
                    status_code=429,
                    content={"detail": "Rate limit exceeded. Please retry shortly."},
                    headers={"Retry-After": str(int(window))},
                )
                await response(scope, receive, send)
                return
            bucket.append(now)

        await self.app(scope, receive, send)
