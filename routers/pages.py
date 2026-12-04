"""Pages HTML statiques (accueil, légal, admin)."""
from fastapi import APIRouter
from fastapi.responses import FileResponse, HTMLResponse

from app.paths import BASE_DIR

router = APIRouter()


def _page(*candidates: str, fallback: str = "<h1>Page en cours de rédaction.</h1>"):
    """Sert le premier fichier existant (insensible à la casse : LICENSE.html / license.html)."""
    for name in candidates:
        path = BASE_DIR / name
        if path.is_file():
            return FileResponse(path, media_type="text/html; charset=utf-8")
    return HTMLResponse(fallback)


@router.get("/", response_class=HTMLResponse)
async def serve_index():
    return _page("index.html", fallback="<h1>Umbrella Engine Online</h1>")


@router.get("/privacy")
@router.get("/privacy.html")
async def privacy_policy():
    return _page("privacy.html", fallback="<h1>Politique de confidentialité</h1>")


@router.get("/terms")
@router.get("/terms.html")
async def terms_of_service():
    return _page("terms.html", fallback="<h1>Conditions d'utilisation</h1>")


@router.get("/license")
@router.get("/LICENSE.html")
@router.get("/license.html")
async def license_page():
    return _page("LICENSE.html", "license.html", fallback="<h1>Licence MIT</h1>")


@router.get("/admin", response_class=HTMLResponse)
async def admin_page():
    return _page("admin.html", fallback="<h1>Admin indisponible</h1>")
