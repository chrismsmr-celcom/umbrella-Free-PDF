"""Routes convert (généré depuis main.py puis nettoyé)."""
import os
import uuid
import shutil
import tempfile
from typing import List
from fastapi import APIRouter, Form, HTTPException
from fastapi import FastAPI, UploadFile, File, HTTPException, Form, BackgroundTasks, Request
from fastapi.responses import FileResponse, StreamingResponse, HTMLResponse, JSONResponse  # AJOUTÉ JSONResponse
from utils.core import cleanup, create_zip_on_disk
from utils.office import (
    convert_to_pdf, pdf_to_word, pdf_to_excel, 
    pdf_to_pptx, pdf_to_pdfa
)
from utils.html_to_pdf import handle_html_to_pdf
from utils.images import images_to_pdf, pdf_to_images
from utils.watermark import apply_watermark
from utils.ocr import handle_ocr
from fastapi import APIRouter, Depends
from app.validation import validate_uploads
from app.deps import SavedUpload, safe_name, secure_filename, handle_batch_response, STORAGE_DIR, batch_processor

router = APIRouter(dependencies=[Depends(validate_uploads)])


@router.post("/convert/office-to-pdf")
async def office_to_pdf_endpoint(
    background_tasks: BackgroundTasks, 
    file: UploadFile = File(...)
):
    # 1. Validation de l'extension pour éviter de lancer LibreOffice pour rien
    allowed_extensions = {'.doc', '.docx', '.xls', '.xlsx', '.ppt', '.pptx', '.odt', '.rtf'}
    ext = os.path.splitext(safe_name(file))[1].lower()
    if ext not in allowed_extensions:
        raise HTTPException(
            status_code=400, 
            detail=f"Extension {ext} non supportée pour la conversion Office."
        )

    # 2. Création d'un répertoire temporaire unique (Isolation)
    temp_dir = tempfile.mkdtemp()
    
    try:
        # Utilisation d'un nom de fichier sécurisé pour éviter les caractères spéciaux
        safe_filename = f"input{ext}" 
        in_p = os.path.join(temp_dir, safe_filename)
        
        # 3. Écriture par morceaux (Chunking) pour économiser la RAM sur les gros fichiers
        with open(in_p, "wb") as f:
            while chunk := await file.read(1024 * 1024): # 1MB chunks
                f.write(chunk)

        # 4. Conversion avec timeout et isolation (via ton utilitaire)
        # Note : Assure-toi que convert_to_pdf utilise l'argument -env:UserInstallation
        result = convert_to_pdf(in_p, temp_dir)
        
        if not result or not os.path.exists(result):
            raise Exception("Le moteur de conversion n'a pas généré de fichier.")

        # 5. Réponse via le handler générique avec nettoyage en arrière-plan
        return handle_batch_response([result], background_tasks, temp_dir)

    except Exception as e:
        # Nettoyage immédiat en cas d'échec avant la réponse
        background_tasks.add_task(cleanup, temp_dir)
        print(f"❌ PRO Error (Office2PDF): {str(e)}")
        raise HTTPException(
            status_code=500, 
            detail="Erreur lors de la conversion du document Office."
        )


@router.post("/convert/pdf-to-word")
async def pdf_to_word_endpoint(background_tasks: BackgroundTasks, file: UploadFile = File(...)):
    temp_dir = tempfile.mkdtemp()
    try:
        in_p = os.path.join(temp_dir, safe_name(file))
        with open(in_p, "wb") as f:
            shutil.copyfileobj(file.file, f)
        
        # --- ÉTAPE 1 : DETECTION INTELLIGENTE ---
        # On vérifie si le PDF a besoin d'un OCR (s'il est vide de texte réel)
        from utils.ocr import needs_ocr, handle_ocr
        
        target_path = in_p
        if needs_ocr(in_p):
            print(f"🔍 Scan détecté pour {safe_name(file)}, lancement de l'OCR avant conversion...")
            ocr_result = handle_ocr(in_p, temp_dir, language="fra")
            if ocr_result:
                target_path = ocr_result # On convertira le PDF "OCRisé"

        # --- ÉTAPE 2 : CONVERSION WORD ---
        # On utilise le PDF (original ou OCRisé) pour générer le .docx
        result = pdf_to_word(target_path, temp_dir)
        
        if result and os.path.exists(result):
            word_mime = "application/vnd.openxmlformats-officedocument.wordprocessingml.document"
            filename_out = os.path.basename(result)
            
            background_tasks.add_task(cleanup, temp_dir)
            
            return FileResponse(
                path=result,
                filename=filename_out,
                media_type=word_mime
            )
            
        raise HTTPException(400, "La conversion Word a échoué.")
    except Exception as e:
        cleanup(temp_dir)
        print(f"🔥 Erreur PDF-to-Word: {e}")
        raise HTTPException(500, detail=str(e))


@router.post("/convert/pdf-to-excel")
async def pdf_to_excel_endpoint(background_tasks: BackgroundTasks, file: UploadFile = File(...)):
    temp_dir = tempfile.mkdtemp()
    try:
        in_p = os.path.join(temp_dir, safe_name(file))
        with open(in_p, "wb") as f:
            shutil.copyfileobj(file.file, f)
            
        result = pdf_to_excel(in_p, temp_dir)
        
        if result and os.path.exists(result):
            # On programme le nettoyage du dossier après la réponse
            background_tasks.add_task(cleanup, temp_dir)
            
            return FileResponse(
                path=result, 
                filename=f"{os.path.splitext(safe_name(file))[0]}.xlsx", 
                media_type="application/vnd.openxmlformats-officedocument.spreadsheetml.sheet"
            )
        
        raise HTTPException(status_code=400, detail="Échec conversion Excel")
        
    except Exception as e:
        cleanup(temp_dir) # Nettoyage immédiat si erreur avant l'envoi
        raise HTTPException(status_code=500, detail=str(e))


@router.post("/convert/pdf-to-pptx")
async def pdf_to_pptx_endpoint(background_tasks: BackgroundTasks, file: UploadFile = File(...)):
    temp_dir = tempfile.mkdtemp()
    try:
        in_p = os.path.join(temp_dir, safe_name(file))
        with open(in_p, "wb") as f:
            shutil.copyfileobj(file.file, f)
            
        result = pdf_to_pptx(in_p, temp_dir)
        
        if result and os.path.exists(result):
            background_tasks.add_task(cleanup, temp_dir)
            
            return FileResponse(
                path=result, 
                filename=f"{os.path.splitext(safe_name(file))[0]}.pptx", 
                media_type="application/vnd.openxmlformats-officedocument.presentationml.presentation"
            )
        
        raise HTTPException(status_code=400, detail="La conversion PowerPoint a échoué.")
        
    except Exception as e:
        cleanup(temp_dir)
        raise HTTPException(status_code=500, detail=str(e))


@router.post("/convert/html-to-pdf")
async def html_to_pdf_endpoint(background_tasks: BackgroundTasks, file: UploadFile = File(None), html_content: str = Form(None)):
    temp_dir = tempfile.mkdtemp()
    try:
        input_data = None
        if file: # Vérifie si un fichier a été uploadé
            in_p = os.path.join(temp_dir, safe_name(file))
            with open(in_p, "wb") as f:
                shutil.copyfileobj(file.file, f)
            input_data = in_p
        elif html_content:
            input_data = html_content
        
        if not input_data:
            raise HTTPException(400, "Aucun contenu HTML ou fichier fourni.")

        result = handle_html_to_pdf(input_data, temp_dir)
        return handle_batch_response([result], background_tasks, temp_dir)
    except Exception as e:
        cleanup(temp_dir)
        raise HTTPException(500, detail=str(e))


@router.post("/convert/ocr")
async def ocr_endpoint(background_tasks: BackgroundTasks, file: UploadFile = File(...), language: str = Form("fra")):
    temp_dir = tempfile.mkdtemp()
    try:
        in_p = os.path.join(temp_dir, safe_name(file))
        with open(in_p, "wb") as f:
            shutil.copyfileobj(file.file, f)
            
        result = handle_ocr(in_p, temp_dir, language)
        
        if result and os.path.exists(result):
            # Optionnel: on n'applique le watermark que si le fichier fait > 0 octets
            if os.path.getsize(result) > 0:
                # apply_watermark(result) # Désactive-le temporairement pour tester si c'est lui qui crash
                background_tasks.add_task(cleanup, temp_dir)
                return FileResponse(result, filename=f"searchable_{safe_name(file)}", media_type="application/pdf")
        
        raise Exception("Le moteur OCR n'a pas pu traiter ce document.")
    except Exception as e:
        cleanup(temp_dir)
        print(f"🔥 Erreur OCR détaillée: {str(e)}")
        raise HTTPException(500, detail=str(e))


@router.post("/convert/images-to-pdf")
async def images_to_pdf_endpoint(background_tasks: BackgroundTasks, files: List[UploadFile] = File(...)):
    temp_dir = tempfile.mkdtemp()
    try:
        paths = []
        for file in files:
            p = os.path.join(temp_dir, f"{uuid.uuid4().hex[:5]}_{safe_name(file)}")
            with open(p, "wb") as f:
                shutil.copyfileobj(file.file, f)
            paths.append(p)
        output_pdf = os.path.join(temp_dir, "umbrella_images.pdf")
        result = images_to_pdf(paths, output_pdf)
        if result and os.path.exists(result):
            apply_watermark(result)
            background_tasks.add_task(cleanup, temp_dir)
            return FileResponse(result, filename="umbrella_images.pdf")
        raise HTTPException(400, "Échec images-to-pdf")
    except Exception as e:
        cleanup(temp_dir)
        raise HTTPException(500, detail=str(e))


@router.post("/convert/batch-pdf-to-jpg")
async def batch_pdf_to_jpg_queue(
    background_tasks: BackgroundTasks,
    files: List[UploadFile] = File(...)
):
    """
    Convertit plusieurs PDF en JPG avec file d'attente (1 par 1)
    Économise la RAM sur Render free
    """
    
    # Validations
    if len(files) > 15:
        raise HTTPException(400, "Maximum 15 fichiers PDF par batch")
    
    if len(files) < 2:
        raise HTTPException(400, "Minimum 2 fichiers pour le mode batch")
    
    # Vérifier tous les fichiers
    total_size = 0
    for file in files:
        if file.content_type != "application/pdf":
            raise HTTPException(400, f"{safe_name(file)} n'est pas un PDF")
        
        # Vérifier la taille
        file.file.seek(0, 2)
        size = file.file.tell()
        file.file.seek(0)
        total_size += size
        
        if size > 50 * 1024 * 1024:  # 50MB
            raise HTTPException(400, f"{safe_name(file)} dépasse 50MB")
    
    if total_size > 500 * 1024 * 1024:  # 500MB total
        raise HTTPException(400, "Taille totale trop élevée (max 500MB)")
    
    # Créer un dossier temporaire pour ce batch
    batch_id = str(uuid.uuid4())
    temp_dir = os.path.join(STORAGE_DIR, f"batch_{batch_id}")
    os.makedirs(temp_dir, exist_ok=True)
    
    # Ajouter à la queue
    saved = []
    for i, up in enumerate(files):
        path = os.path.join(temp_dir, f"{i}_{safe_name(up)}")
        with open(path, "wb") as out:
            shutil.copyfileobj(up.file, out)
        saved.append(SavedUpload(filename=safe_name(up), path=path))

    task_id = await batch_processor.add_batch(
        task_id=batch_id,
        files=saved,
        temp_dir=temp_dir
    )
    
    return {
        "batch_id": batch_id,
        "status": "queued",
        "total_files": len(files),
        "check_status_url": f"/convert/batch-status/{batch_id}"
    }


@router.get("/convert/batch-status/{batch_id}")
async def get_batch_status(batch_id: str):
    """Vérifie la progression du batch"""
    status = batch_processor.get_status(batch_id)
    
    if "error" in status:
        raise HTTPException(404, status["error"])
    
    return status


@router.get("/convert/batch-result/{batch_id}")
async def get_batch_result(
    batch_id: str,
    background_tasks: BackgroundTasks
):
    """Télécharge le résultat du batch une fois terminé"""
    
    status = batch_processor.get_status(batch_id)
    
    if status.get("status") != "completed":
        raise HTTPException(400, "Batch pas encore terminé")
    
    results = batch_processor.get_results(batch_id)
    
    if not results:
        raise HTTPException(500, "Aucun résultat généré")
    
    # Récupérer le dossier temporaire
    task = batch_processor.tasks.get(batch_id)
    temp_dir = task.temp_dir if task else tempfile.mkdtemp()
    
    # Nettoyer la tâche après téléchargement
    def cleanup_batch():
        batch_processor.cleanup_task(batch_id)
    
    background_tasks.add_task(cleanup_batch)
    
    return handle_batch_response(results, background_tasks, temp_dir)


@router.post("/convert/pdf-to-jpg")
async def pdf_to_jpg_endpoint(
    background_tasks: BackgroundTasks, 
    files: List[UploadFile] = File(...)  # Changé de 'file' à 'files'
):
    """Convertit un ou plusieurs PDFs en JPG"""
    temp_dir = tempfile.mkdtemp()
    all_processed_files = []
    
    try:
        for idx, file in enumerate(files):
            if file.content_type != "application/pdf":
                continue
            
            # Sauvegarder le fichier
            safe_name = secure_filename(safe_name(file))
            file_path = os.path.join(temp_dir, f"input_{idx}_{safe_name}")
            
            with open(file_path, "wb") as f:
                shutil.copyfileobj(file.file, f)
            
            # Générer un préfixe unique pour chaque PDF
            base_name = os.path.splitext(safe_name)[0]
            
            # Convertir ce PDF en images avec préfixe unique
            images = pdf_to_images(file_path, temp_dir, prefix=base_name)
            all_processed_files.extend(images)
            
            # Nettoyer le PDF temporaire
            if os.path.exists(file_path):
                os.remove(file_path)
        
        if not all_processed_files:
            raise HTTPException(400, "Aucune image générée")
        
        return handle_batch_response(all_processed_files, background_tasks, temp_dir)
        
    except Exception as e:
        cleanup(temp_dir)
        raise HTTPException(500, detail=str(e))

