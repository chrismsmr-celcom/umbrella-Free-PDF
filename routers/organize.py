"""Routes organize (généré depuis main.py puis nettoyé)."""
import os
import uuid
import shutil
import tempfile
import time
from typing import List
from fastapi import APIRouter, Form, HTTPException
from fastapi import FastAPI, UploadFile, File, HTTPException, Form, BackgroundTasks, Request
from fastapi.responses import FileResponse, StreamingResponse, HTMLResponse, JSONResponse  # AJOUTÉ JSONResponse
from utils.core import cleanup, create_zip_on_disk
from utils.organize import handle_extract, handle_remove, handle_reorder
from utils.merge import handle_merge
from utils.split import handle_split
from utils.watermark import apply_watermark
from fastapi import APIRouter, Depends
from app.validation import validate_uploads
from app.deps import safe_name, handle_batch_response

router = APIRouter(dependencies=[Depends(validate_uploads)])


@router.post("/organize/merge")
async def merge_endpoint(background_tasks: BackgroundTasks, files: List[UploadFile] = File(...)):
    temp_dir = tempfile.mkdtemp()
    try:
        paths = []
        for file in files:
            p = os.path.join(temp_dir, f"{uuid.uuid4().hex[:5]}_{safe_name(file)}")
            with open(p, "wb") as f:
                shutil.copyfileobj(file.file, f)
            paths.append(p)
        result = handle_merge(paths, temp_dir)
        if result:
            apply_watermark(result)
            background_tasks.add_task(cleanup, temp_dir)
            return FileResponse(result, filename="umbrella_merged.pdf")
        raise Exception("Échec de la fusion")
    except Exception as e:
        cleanup(temp_dir)
        raise HTTPException(500, detail=str(e))


@router.post("/organize/split")
async def split_endpoint(background_tasks: BackgroundTasks, file: UploadFile = File(...)):
    temp_dir = tempfile.mkdtemp()
    try:
        in_p = os.path.join(temp_dir, safe_name(file))
        with open(in_p, "wb") as f:
            shutil.copyfileobj(file.file, f)
        processed_files = handle_split(in_p, temp_dir)
        return handle_batch_response(processed_files, background_tasks, temp_dir)
    except Exception as e:
        cleanup(temp_dir)
        raise HTTPException(500, detail=str(e))


@router.post("/organize/reorder")
async def reorder_endpoint(background_tasks: BackgroundTasks, file: UploadFile = File(...), pages: str = Form(...)):
    temp_dir = tempfile.mkdtemp()
    try:
        # Nettoyage de la chaîne de pages (ex: "1,3,2" -> "1,3,2")
        pages = pages.strip()
        if not pages:
            raise HTTPException(400, "Aucun ordre de page reçu.")
            
        in_p = os.path.join(temp_dir, safe_name(file))
        with open(in_p, "wb") as f:
            shutil.copyfileobj(file.file, f)
            
        result = handle_reorder(in_p, pages, temp_dir)
        
        if result and os.path.exists(result):
            # IMPORTANT : On retourne le fichier directement avec FileResponse 
            # si tu ne veux pas passer par handle_batch_response qui peut zipper
            from fastapi.responses import FileResponse
            background_tasks.add_task(cleanup, temp_dir)
            return FileResponse(
                result, 
                media_type="application/pdf", 
                filename=f"umbrella_reordered_{int(time.time())}.pdf"
            )
        
        raise HTTPException(400, "Erreur lors du traitement PDF.")
    except Exception as e:
        if os.path.exists(temp_dir): shutil.rmtree(temp_dir)
        raise HTTPException(500, detail=str(e))


@router.post("/organize/extract")
async def extract_endpoint(background_tasks: BackgroundTasks, file: UploadFile = File(...), pages: str = Form(...)):
    temp_dir = tempfile.mkdtemp()
    try:
        in_p = os.path.join(temp_dir, safe_name(file))
        with open(in_p, "wb") as f:
            shutil.copyfileobj(file.file, f)
        result = handle_extract(in_p, pages, temp_dir)
        if result:
            apply_watermark(result)
            background_tasks.add_task(cleanup, temp_dir)
            return FileResponse(result, filename=f"extracted_{safe_name(file)}")
        raise HTTPException(400, "Erreur lors de l'extraction.")
    except Exception as e:
        cleanup(temp_dir)
        raise HTTPException(500, detail=str(e))


@router.post("/organize/remove")
async def remove_endpoint(background_tasks: BackgroundTasks, file: UploadFile = File(...), pages: str = Form(...)):
    temp_dir = tempfile.mkdtemp()
    try:
        in_p = os.path.join(temp_dir, safe_name(file))
        with open(in_p, "wb") as f:
            shutil.copyfileobj(file.file, f)
        result = handle_remove(in_p, pages, temp_dir)
        if result:
            apply_watermark(result)
            background_tasks.add_task(cleanup, temp_dir)
            return FileResponse(result, filename=f"cleaned_{safe_name(file)}")
        raise HTTPException(400, "Erreur lors de la suppression.")
    except Exception as e:
        cleanup(temp_dir)
        raise HTTPException(500, detail=str(e))

