# ☂️ Umbrella PDF Engine — v3.1

Boîte à outils PDF open-source (FastAPI) : fusion/découpe, conversions Office, OCR, signature, traduction,
scan mobile, IA et outils avancés — avec une interface moderne (sidebar rétractable, thème sombre, animations).

## Démarrage

```bash
cp .env.example .env                 # puis adaptez
pip install -r requirements-dev.txt
uvicorn main:app --reload --port 10000
# ou : docker compose up --build
```
Dépendances système : `tesseract-ocr`, `ghostscript`, `poppler-utils`, `libreoffice`, **Java** (tabula-py, PDF→Excel).

## Architecture

```
main.py            app FastAPI : lifespan, middleware, routers
app/               config, validation des uploads, rate limit, auth admin, file de jobs
routers/           system, pages, organize, convert, edit, security, scan, ai, tools, jobs, admin
utils/             logique métier PDF + ai.py + tools_extra.py
static/            css/modern.css, js/ui.js (UI moderne)
tests/             pytest (unitaires + API)
```

## Sécurité

| Protection | Détail |
|---|---|
| Uploads | taille max par fichier (`MAX_FILE_MB`=50) et par requête (`MAX_REQUEST_MB`), extension autorisée + **signature réelle** (`%PDF-`, JPEG, PNG, ZIP/OLE…) |
| Noms de fichiers | `secure_filename` partout (plus de path traversal) |
| Rate limiting | par IP : `RATE_POST_PER_MIN`, `RATE_GET_PER_MIN`, `RATE_PER_HOUR` → HTTP 429 |
| CORS | `CORS_ORIGINS` configurable (à restreindre en production) |
| Admin | `/admin` actif seulement si `ADMIN_PASSWORD` défini ; jeton signé en en-tête `Authorization`, verrouillage après 5 échecs |
| Scan mobile | identifiants de session 96 bits, plus de session « test », résultats limités aux sessions existantes |
| Cache | JSON (plus de `pickle`) |

## Nouvelles API

- `POST /tools/rotate`, `/tools/page-numbers`, `/tools/header-footer`, `/tools/pdf-to-text`
- `POST /tools/metadata/read|update`, `/tools/compare`, `/tools/redact`, `/tools/forms/extract`
- `POST /edit/intelligence` et `POST /edit/chat` : DeepSeek si `DEEPSEEK_API_KEY`, sinon mode hors ligne
- Jobs asynchrones : `POST /jobs/{ocr|office-to-pdf|compress|translate}` → `GET /jobs/status/{id}` → `GET /jobs/result/{id}`
  (le front les utilise automatiquement, avec barre de progression)

## Interface

Sidebar rétractable (**Ctrl+B**), thème clair/sombre, **Ctrl+K** pour chercher un outil, animations
(`prefers-reduced-motion` respecté), glisser-déposer plein écran, groupe « 7. Advanced Tools ».

## Tests

```bash
pytest -q
```
La CI GitHub (`.github/workflows/ci.yml`) les lance à chaque push.

## Déploiement Render

Définissez `ADMIN_PASSWORD` (et `DEEPSEEK_API_KEY`) dans le dashboard, adaptez `CORS_ORIGINS`.

## Licence
MIT — voir `LICENSE`.
