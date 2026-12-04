"""Routes scan (généré depuis main.py puis nettoyé)."""
import os
import uuid
import shutil
import time
from fastapi import APIRouter, Form, HTTPException
from fastapi import FastAPI, UploadFile, File, HTTPException, Form, BackgroundTasks, Request
from fastapi.responses import FileResponse, StreamingResponse, HTMLResponse, JSONResponse  # AJOUTÉ JSONResponse
from utils.scan import handle_scan_effect
from fastapi import APIRouter, Depends
from app.validation import validate_uploads
from app.deps import safe_name, scan_sessions, STORAGE_DIR, cleanup_expired_scans

router = APIRouter(dependencies=[Depends(validate_uploads)])


@router.get("/scan/generate-session")
async def generate_scan_session(request: Request, background_tasks: BackgroundTasks):
    """
    Prépare une nouvelle session de scan et déclenche le nettoyage des anciennes.
    """
    background_tasks.add_task(cleanup_expired_scans)
    
    session_id = uuid.uuid4().hex[:24]
    # Initialisation de la session avec le timestamp actuel
    scan_sessions[session_id] = {"path": None, "timestamp": time.time()}
    
    # Construction de l'URL absolue pour le QR Code / Mobile
    host_url = str(request.base_url).rstrip('/')
    return {
        "session_id": session_id, 
        "url": f"{host_url}/mobile-scan?s={session_id}"
    }


@router.get("/mobile-scan", response_class=HTMLResponse)
async def serve_mobile_scan_page(request: Request, s: str = None):
    """
    Sert l'interface de capture mobile.
    """
    if not s or (s not in scan_sessions):
         raise HTTPException(status_code=403, detail="Session invalide ou expirée")

    page_path = "mobile_scan.html"
    if os.path.exists(page_path):
        with open(page_path, "r", encoding="utf-8") as f:
            return f.read()
    return HTMLResponse("<h1>Erreur : Interface mobile introuvable</h1>", status_code=404)


@router.post("/scan/upload-mobile/{session_id}")
async def upload_from_mobile(
    session_id: str, 
    file: UploadFile = File(...), 
    mode: str = Form("color")
):
    """
    Réceptionne l'image du mobile, applique l'effet scan et génère le PDF.
    """
    if session_id not in scan_sessions:
        raise HTTPException(status_code=404, detail="Session expirée")

    try:
        # Sécurisation du fichier temporaire
        file_id = uuid.uuid4().hex[:6]
        ext = os.path.splitext(safe_name(file))[1] or ".jpg"
        temp_img_path = os.path.join(STORAGE_DIR, f"raw_{file_id}{ext}")

        # Sauvegarde sur disque pour éviter de saturer la RAM
        with open(temp_img_path, "wb") as buffer:
            shutil.copyfileobj(file.file, buffer)

        # Appel du traitement d'image (ton utilitaire)
        from utils.scan import handle_scan_effect
        scanned_pdf = handle_scan_effect(temp_img_path, STORAGE_DIR, mode=mode)

        if scanned_pdf and os.path.exists(scanned_pdf):
            # Mise à jour de la session avec le chemin du PDF final
            scan_sessions[session_id] = {
                "path": scanned_pdf,
                "timestamp": time.time() # Refresh du timer
            }
            # Nettoyage immédiat de l'image brute (raw)
            if os.path.exists(temp_img_path): os.remove(temp_img_path)
            
            return {"status": "success", "message": "Document prêt"}
        
        raise Exception("Le traitement de l'image a échoué.")

    except Exception as e:
        print(f"❌ Erreur Scan Mobile: {e}")
        raise HTTPException(status_code=500, detail="Erreur interne de traitement")


@router.get("/scan/check-session/{session_id}")
async def check_session(session_id: str):
    """
    Le PC interroge cette route pour savoir si le mobile a fini l'upload.
    """
    session_data = scan_sessions.get(session_id)
    if session_data and session_data["path"] and os.path.exists(session_data["path"]):
        return {
            "ready": True, 
            "filename": os.path.basename(session_data["path"])
        }
    return {"ready": False}


@router.get("/scan/get-result/{filename}")
async def get_scan_result(filename: str, background_tasks: BackgroundTasks):
    # Sécurité : on nettoie le nom de fichier
    safe_filename = os.path.basename(filename)
    # Assure-toi que STORAGE_DIR pointe bien au même endroit que lors de l'upload
    file_path = os.path.join(STORAGE_DIR, safe_filename)

    owned = any(d.get("path") and os.path.basename(d["path"]) == safe_filename
                for d in scan_sessions.values())
    if not owned or not os.path.exists(file_path):
        raise HTTPException(status_code=404, detail="Fichier introuvable")

    # On ajoute un petit délai avant la suppression pour laisser le temps au stream de finir
    def delayed_remove(path):
        time.sleep(5) # Attendre 5 secondes après l'envoi
        if os.path.exists(path):
            os.remove(path)

    background_tasks.add_task(delayed_remove, file_path)
    
    return FileResponse(
        file_path, 
        media_type="application/pdf", 
        filename="umbrella_scan.pdf"
    )

    raise HTTPException(status_code=404, detail="Fichier introuvable")

