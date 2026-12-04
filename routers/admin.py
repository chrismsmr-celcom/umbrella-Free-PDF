"""Administration : métriques d'exploitation uniquement (aucun fichier utilisateur n'est stocké/exposé)."""
import os
import shutil

from fastapi import APIRouter, Depends, HTTPException, Request
from pydantic import BaseModel

from app import auth
from app.config import settings
from app.deps import STORAGE_DIR, cleanup_expired_scans, scan_sessions
from app.jobs import job_manager
from app.middleware import client_ip, metrics

router = APIRouter(prefix="/admin")


class LoginBody(BaseModel):
    password: str


def _dir_size_mb(path: str) -> float:
    total = 0
    for root, _dirs, files in os.walk(path):
        for f in files:
            try:
                total += os.path.getsize(os.path.join(root, f))
            except OSError:
                pass
    return round(total / 1024 / 1024, 2)


@router.post("/login")
async def login(body: LoginBody, request: Request):
    if not auth.check_password(client_ip(request.scope), body.password):
        raise HTTPException(401, "Mot de passe incorrect")
    return {"token": auth.make_token(), "expires_in": settings.ADMIN_TOKEN_TTL}


@router.get("/dashboard", dependencies=[Depends(auth.require_admin)])
async def dashboard():
    jobs = list(job_manager.jobs.values())
    return {
        "version": settings.VERSION,
        "env": settings.ENV,
        **metrics.snapshot(),
        "scan_sessions_active": len(scan_sessions),
        "jobs_active": sum(1 for j in jobs if j.status in ("queued", "processing")),
        "jobs_total": len(jobs),
        "scan_storage_mb": _dir_size_mb(STORAGE_DIR),
        "limits": {"max_file_mb": settings.MAX_FILE_MB, "max_request_mb": settings.MAX_REQUEST_MB,
                   "post_per_min": settings.RATE_POST_PER_MIN, "get_per_min": settings.RATE_GET_PER_MIN},
        "ai_provider": "deepseek" if settings.DEEPSEEK_API_KEY else "offline",
    }


@router.post("/purge", dependencies=[Depends(auth.require_admin)])
async def purge():
    """Force le nettoyage des sessions de scan expirées et des jobs terminés."""
    before = len(scan_sessions)
    cleanup_expired_scans()
    return {"scan_sessions_removed": before - len(scan_sessions), "jobs_removed": job_manager.purge_expired()}
