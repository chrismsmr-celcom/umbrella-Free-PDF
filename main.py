"""Umbrella PDF Engine — point d'entrée FastAPI (v3.1)."""
import asyncio
import os
import traceback
from contextlib import asynccontextmanager

from fastapi import FastAPI, Request
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import JSONResponse
from fastapi.staticfiles import StaticFiles

from app.config import settings
from app.deps import batch_processor, cleanup_expired_scans
from app.jobs import job_manager
from app.middleware import GuardMiddleware
from app.paths import BASE_DIR
from routers import admin, ai, convert, edit, jobs, organize, pages, scan, security, system, tools


async def _janitor():
    """Nettoyage périodique : sessions de scan expirées et jobs terminés."""
    while True:
        await asyncio.sleep(60)
        try:
            cleanup_expired_scans()
            job_manager.purge_expired()
        except Exception as e:  # noqa: BLE001
            print(f"⚠️ Janitor: {e}")


@asynccontextmanager
async def lifespan(_app: FastAPI):
    await batch_processor.start_worker()
    job_manager.start()
    janitor = asyncio.create_task(_janitor())
    print(f"✅ Umbrella PDF Engine {settings.VERSION} démarré ({settings.ENV})")
    yield
    janitor.cancel()


app = FastAPI(
    title="Umbrella PDF Engine PRO",
    version=settings.VERSION,
    lifespan=lifespan,
    docs_url="/docs" if settings.DOCS_ENABLED else None,
    redoc_url=None,
    openapi_url="/openapi.json" if settings.DOCS_ENABLED else None,
)

# Ordre : le dernier ajouté est le plus externe -> CORS enveloppe Guard (429/413 ont les bons en-têtes)
app.add_middleware(GuardMiddleware)
app.add_middleware(
    CORSMiddleware,
    allow_origins=settings.CORS_ORIGINS,
    allow_credentials=False,
    allow_methods=["*"],
    allow_headers=["*"],
    expose_headers=["Content-Disposition"],
)


@app.exception_handler(Exception)
async def global_exception_handler(_request: Request, exc: Exception):
    traceback.print_exc()
    detail = "Erreur interne du serveur." if settings.ENV == "production" else f"Erreur interne: {exc}"
    return JSONResponse(status_code=500, content={"detail": detail})


for _dir in ("assets", "static"):
    if (BASE_DIR / _dir).is_dir():
        app.mount(f"/{_dir}", StaticFiles(directory=str(BASE_DIR / _dir)), name=_dir)

for _r in (system, pages, organize, convert, edit, security, scan, ai, tools, jobs, admin):
    app.include_router(_r.router)

if __name__ == "__main__":
    import uvicorn
    uvicorn.run("main:app", host="0.0.0.0", port=int(os.getenv("PORT", 10000)))
