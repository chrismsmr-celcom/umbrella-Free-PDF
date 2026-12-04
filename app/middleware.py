"""Middleware ASGI : limite de taille, rate limiting par IP, en-têtes de sécurité, métriques."""
import time
from collections import defaultdict, deque
from typing import Deque, Dict, Tuple

from starlette.datastructures import MutableHeaders
from starlette.responses import JSONResponse

from .config import settings

EXEMPT_PREFIXES = ("/health", "/keep-alive", "/ping", "/assets", "/static", "/sw.js")
SECURITY_HEADERS = {
    "X-Content-Type-Options": "nosniff",
    "X-Frame-Options": "SAMEORIGIN",
    "Referrer-Policy": "strict-origin-when-cross-origin",
    "Permissions-Policy": "camera=(self), microphone=(), geolocation=()",
}


class Metrics:
    def __init__(self):
        self.started = time.time()
        self.total = 0
        self.by_status: Dict[str, int] = defaultdict(int)
        self.rate_limited = 0
        self.rejected_too_large = 0

    def snapshot(self) -> dict:
        return {
            "uptime_seconds": round(time.time() - self.started, 1),
            "requests_total": self.total,
            "by_status": dict(self.by_status),
            "rate_limited": self.rate_limited,
            "rejected_too_large": self.rejected_too_large,
        }


metrics = Metrics()


class RateLimiter:
    """Fenêtre glissante en mémoire (minute + heure) par (IP, catégorie)."""

    def __init__(self):
        self.hits: Dict[Tuple[str, str], Deque[float]] = defaultdict(deque)
        self._last_prune = time.time()

    def check(self, ip: str, bucket: str, per_min: int, per_hour: int, now: float = None) -> int:
        """Retourne 0 si autorisé, sinon le nombre de secondes avant retry."""
        now = now or time.time()
        q = self.hits[(ip, bucket)]
        while q and now - q[0] > 3600:
            q.popleft()
        last_min = [t for t in q if now - t <= 60]
        if len(last_min) >= per_min:
            return max(1, int(60 - (now - last_min[0])) + 1)
        if len(q) >= per_hour:
            return max(1, int(3600 - (now - q[0])) + 1)
        q.append(now)
        if now - self._last_prune > 300:
            self._prune(now)
        return 0

    def _prune(self, now: float):
        self._last_prune = now
        for key in [k for k, q in self.hits.items() if not q or now - q[-1] > 3600]:
            self.hits.pop(key, None)


limiter = RateLimiter()


def client_ip(scope) -> str:
    if settings.TRUST_PROXY:
        for k, v in scope.get("headers", []):
            if k == b"x-forwarded-for":
                return v.decode("latin-1").split(",")[0].strip() or "anon"
    client = scope.get("client")
    return client[0] if client else "anon"


class GuardMiddleware:
    def __init__(self, app):
        self.app = app

    async def __call__(self, scope, receive, send):
        if scope["type"] != "http":
            return await self.app(scope, receive, send)

        path, method = scope["path"], scope["method"]
        headers = {k: v for k, v in scope.get("headers", [])}

        # 1) Taille de requête
        if method in ("POST", "PUT", "PATCH"):
            cl = headers.get(b"content-length", b"")
            if cl.isdigit() and int(cl) > settings.max_request_bytes:
                metrics.rejected_too_large += 1
                resp = JSONResponse(
                    {"detail": f"Requête trop volumineuse (max {settings.MAX_REQUEST_MB} Mo)"}, status_code=413)
                return await resp(scope, receive, send)

        # 2) Rate limiting
        if settings.RATE_LIMIT_ENABLED and not path.startswith(EXEMPT_PREFIXES) and method != "OPTIONS":
            heavy = method in ("POST", "PUT", "DELETE", "PATCH")
            per_min = settings.RATE_POST_PER_MIN if heavy else settings.RATE_GET_PER_MIN
            wait = limiter.check(client_ip(scope), "heavy" if heavy else "light", per_min, settings.RATE_PER_HOUR)
            if wait:
                metrics.rate_limited += 1
                resp = JSONResponse(
                    {"detail": "Trop de requêtes. Réessayez dans quelques instants."},
                    status_code=429, headers={"Retry-After": str(wait)})
                return await resp(scope, receive, send)

        # 3) En-têtes de sécurité + métriques
        async def send_wrapper(message):
            if message["type"] == "http.response.start":
                h = MutableHeaders(scope=message)
                for k, v in SECURITY_HEADERS.items():
                    h.setdefault(k, v)
                metrics.total += 1
                metrics.by_status[str(message["status"])] += 1
            await send(message)

        await self.app(scope, receive, send_wrapper)
