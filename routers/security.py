"""Routes security (généré depuis main.py puis nettoyé)."""
import os
import shutil
import tempfile
from fastapi import APIRouter, Form, HTTPException
from fastapi import FastAPI, UploadFile, File, HTTPException, Form, BackgroundTasks, Request
from utils.core import cleanup, create_zip_on_disk
from utils.security import protect_pdf
from fastapi import APIRouter, Depends
from app.validation import validate_uploads
from app.deps import safe_name, handle_batch_response

router = APIRouter(dependencies=[Depends(validate_uploads)])


@router.post("/security/protect")
async def protect_pdf_endpoint(
    background_tasks: BackgroundTasks, 
    file: UploadFile = File(...), 
    password: str = Form(...) # Le mot de passe envoyé par le modale
):
    temp_dir = tempfile.mkdtemp()
    try:
        in_p = os.path.join(temp_dir, safe_name(file))
        with open(in_p, "wb") as f:
            shutil.copyfileobj(file.file, f)
            
        result = protect_pdf(in_p, temp_dir, password)
        
        if result:
            return handle_batch_response([result], background_tasks, temp_dir)
        raise HTTPException(400, "Échec de la protection du PDF")
    except Exception as e:
        cleanup(temp_dir)
        raise HTTPException(500, detail=str(e))


@router.post("/edit/unlock")
async def unlock_pdf_endpoint(
    background_tasks: BackgroundTasks, 
    file: UploadFile = File(...), 
    password: str = Form(...) 
):
    temp_dir = tempfile.mkdtemp()
    try:
        from utils.security import unlock_pdf # Assure-toi d'avoir cette fonction
        in_p = os.path.join(temp_dir, safe_name(file))
        with open(in_p, "wb") as f:
            shutil.copyfileobj(file.file, f)
            
        result = unlock_pdf(in_p, temp_dir, password)
        
        if result:
            return handle_batch_response([result], background_tasks, temp_dir)
        raise HTTPException(400, "Mot de passe incorrect ou erreur de déverrouillage")
    except Exception as e:
        cleanup(temp_dir)
        raise HTTPException(500, detail=str(e))

