"""Santé / keep-alive / service worker."""
import time

from fastapi import APIRouter
from fastapi.responses import FileResponse, PlainTextResponse

from app.config import settings
from app.deps import start_time
from app.paths import BASE_DIR

router = APIRouter()


@router.get("/keep-alive")
async def keep_alive():
    """Ping minimal (UptimeRobot / GitHub Actions) pour éviter la mise en veille sur Render."""
    return {"status": "alive", "timestamp": time.time(), "service": "Umbrella PDF Engine",
            "uptime": round(time.time() - start_time, 2)}


@router.head("/keep-alive")
async def keep_alive_head():
    return {"status": "ok"}


@router.get("/health")
async def health_check():
    return {"status": "healthy", "version": settings.VERSION,
            "uptime_seconds": round(time.time() - start_time, 2), "timestamp": time.time()}


@router.get("/ping", response_class=PlainTextResponse)
async def ping():
    return "pong"


@router.get("/sw.js")
async def get_sw():
    return FileResponse(BASE_DIR / "sw.js", media_type="application/javascript",
                        headers={"Cache-Control": "no-cache", "Service-Worker-Allowed": "/"})
