"""Authentification admin : mot de passe -> jeton signé HMAC à durée limitée."""
import hashlib
import hmac
import time
from collections import defaultdict
from typing import Dict, List

from fastapi import HTTPException, Request

from .config import settings

_failures: Dict[str, List[float]] = defaultdict(list)
MAX_FAILS, LOCK_SECONDS = 5, 900


def _sign(payload: str) -> str:
    return hmac.new(settings.SECRET_KEY.encode(), payload.encode(), hashlib.sha256).hexdigest()


def make_token(ttl: int = None) -> str:
    exp = int(time.time()) + (ttl or settings.ADMIN_TOKEN_TTL)
    return f"{exp}.{_sign(str(exp))}"


def verify_token(token: str) -> bool:
    try:
        exp, sig = token.split(".", 1)
        return hmac.compare_digest(sig, _sign(exp)) and int(exp) > time.time()
    except Exception:
        return False


def check_password(ip: str, password: str) -> bool:
    if not settings.ADMIN_PASSWORD:
        raise HTTPException(503, "Administration désactivée (ADMIN_PASSWORD non défini).")
    now = time.time()
    _failures[ip] = [t for t in _failures[ip] if now - t < LOCK_SECONDS]
    if len(_failures[ip]) >= MAX_FAILS:
        raise HTTPException(429, "Trop de tentatives. Réessayez plus tard.")
    if hmac.compare_digest(password.encode(), settings.ADMIN_PASSWORD.encode()):
        _failures.pop(ip, None)
        return True
    _failures[ip].append(now)
    return False


async def require_admin(request: Request) -> None:
    """Dépendance : exige `Authorization: Bearer <jeton>` (jamais dans l'URL)."""
    auth = request.headers.get("authorization", "")
    if not auth.lower().startswith("bearer ") or not verify_token(auth[7:].strip()):
        raise HTTPException(401, "Non autorisé")
