"""Routes edit (généré depuis main.py puis nettoyé)."""
import os
import uuid
import shutil
import tempfile
import base64
from PIL import Image, ImageOps
from fastapi import APIRouter, Form, HTTPException
from fastapi import FastAPI, UploadFile, File, HTTPException, Form, BackgroundTasks, Request
from fastapi.responses import FileResponse, StreamingResponse, HTMLResponse, JSONResponse  # AJOUTÉ JSONResponse
from PIL import Image
from utils.core import cleanup, create_zip_on_disk
from utils.sign_utils import process_pdf_signature
from utils.office import (
    convert_to_pdf, pdf_to_word, pdf_to_excel, 
    pdf_to_pptx, pdf_to_pdfa
)
from utils.watermark import apply_watermark
from utils.repair import handle_repair
from utils.compress import handle_compress
from fastapi import APIRouter, Depends
from app.validation import validate_uploads
from app.deps import safe_name, handle_batch_response

router = APIRouter(dependencies=[Depends(validate_uploads)])


@router.post("/edit/process")
async def edit_document(
    file: UploadFile = File(...),
    rotation: int = Form(0),
    x: float = Form(None),
    y: float = Form(None),
    w: float = Form(None),
    h: float = Form(None)
):
    # Récupérer l'extension originale
    ext = os.path.splitext(safe_name(file))[1].lower() or ".pdf"
    temp_in = f"temp_in_{uuid.uuid4().hex}{ext}"
    temp_out = f"edit_result_{uuid.uuid4().hex}.pdf"
    
    try:
        with open(temp_in, "wb") as f:
            shutil.copyfileobj(file.file, f)
            
        crop = {"x": x, "y": y, "w": w, "h": h} if x is not None else None
        
        from utils.edit import process_edit
        process_edit(temp_in, temp_out, rotation, crop)
        
        return FileResponse(temp_out, media_type="application/pdf", filename="umbrella_edited.pdf")
    except Exception as e:
        print(f"Erreur Edit: {e}")
        raise HTTPException(status_code=500, detail=str(e))
    finally:
        # ICI : Il faut absolument 4 espaces devant le "if"
        if os.path.exists(temp_in): 
            os.remove(temp_in)


@router.post("/edit/save-final")
async def save_final_edit(
    background_tasks: BackgroundTasks,
    image_data: str = Form(...), 
    filename: str = Form(...)
):
    # 1. Création sécurisée du dossier temporaire
    temp_dir = tempfile.mkdtemp()
    # Nettoyage du nom de fichier pour éviter les problèmes d'extension double
    base_name = os.path.basename(filename).replace(".pdf", "")
    final_pdf_path = os.path.join(temp_dir, f"fixed_{base_name}.pdf")
    
    try:
        # 2. Décodage robuste du Base64
        # Le JS envoie souvent "data:image/png;base64,iVBOR..."
        try:
            if "," in image_data:
                header, imgstr = image_data.split(',')
            else:
                imgstr = image_data
            
            img_bytes = base64.b64decode(imgstr)
        except Exception as decode_err:
            print(f"Erreur décodage Base64: {decode_err}")
            raise HTTPException(status_code=400, detail="Données d'image corrompues.")

        temp_png_path = os.path.join(temp_dir, "canvas_overlay.png")
        with open(temp_png_path, "wb") as f:
            f.write(img_bytes)

        # 3. Traitement Pillow (Flattening)
        with Image.open(temp_png_path) as img:
            # Conversion en RGB indispensable pour le format PDF (qui ne gère pas la transparence PNG)
            # Cela "écrase" les calques et valide les biffures (redactions)
            rgb_img = img.convert("RGB")
            # 300 DPI pour une qualité professionnelle
            rgb_img.save(final_pdf_path, "PDF", resolution=300.0)

        # 4. Réponse avec tâche de fond pour supprimer le dossier complet
        return FileResponse(
            path=final_pdf_path,
            filename=f"umbrella_pro_{base_name}.pdf",
            media_type="application/pdf",
            background=background_tasks.add_task(cleanup, temp_dir)
        )

    except Exception as e:
        # Nettoyage immédiat en cas d'erreur
        cleanup(temp_dir)
        print(f"❌ Erreur Export Pro: {e}")
        # On renvoie l'erreur réelle pour le débuggage (à masquer en prod si besoin)
        raise HTTPException(status_code=500, detail=str(e))


@router.post("/edit/compress")
async def compress_endpoint(background_tasks: BackgroundTasks, file: UploadFile = File(...), quality: str = Form("medium")):
    temp_dir = tempfile.mkdtemp()
    try:
        in_p = os.path.join(temp_dir, safe_name(file))
        with open(in_p, "wb") as f:
            shutil.copyfileobj(file.file, f)
        result = handle_compress(in_p, temp_dir, quality)
        if result:
            apply_watermark(result)
            background_tasks.add_task(cleanup, temp_dir)
            return FileResponse(result, filename=f"compressed_{safe_name(file)}")
        raise HTTPException(400, "Échec compression")
    except Exception as e:
        cleanup(temp_dir)
        raise HTTPException(500, detail=str(e))


@router.post("/edit/repair")
async def repair_endpoint(background_tasks: BackgroundTasks, file: UploadFile = File(...)):
    temp_dir = tempfile.mkdtemp()
    try:
        in_p = os.path.join(temp_dir, safe_name(file))
        with open(in_p, "wb") as f:
            shutil.copyfileobj(file.file, f)
        result = handle_repair(in_p, temp_dir)
        if result:
            apply_watermark(result)
            background_tasks.add_task(cleanup, temp_dir)
            return FileResponse(result, filename="umbrella_repaired.pdf")
        raise HTTPException(400, "PDF trop endommagé")
    except Exception as e:
        cleanup(temp_dir)
        raise HTTPException(500, detail=str(e))


@router.post("/edit/pdf-to-pdfa")
async def pdf_to_pdfa_endpoint(background_tasks: BackgroundTasks, file: UploadFile = File(...)):
    temp_dir = tempfile.mkdtemp()
    try:
        in_p = os.path.join(temp_dir, safe_name(file))
        with open(in_p, "wb") as f:
            shutil.copyfileobj(file.file, f)
            
        result = pdf_to_pdfa(in_p, temp_dir)
        
        if result and os.path.exists(result):
            return handle_batch_response([result], background_tasks, temp_dir)
        
        raise HTTPException(status_code=400, detail="Échec de l'archivage PDF/A.")
    except Exception as e:
        cleanup(temp_dir)
        print(f"❌ Erreur Route PDF/A: {e}")
        raise HTTPException(status_code=500, detail=str(e))


@router.post("/edit/sign")
async def sign_document(
    background_tasks: BackgroundTasks,
    file: UploadFile = File(...),
    signature_base64: str = Form(...),
    signature_position: str = Form("bottom-left"),
    signature_all_pages: bool = Form(False)
):
    """
    Signe un PDF avec choix de l'emplacement
    """
    temp_dir = tempfile.mkdtemp()
    try:
        in_p = os.path.join(temp_dir, safe_name(file))
        with open(in_p, "wb") as buffer:
            shutil.copyfileobj(file.file, buffer)
        
        with open(in_p, "rb") as f:
            file_bytes = f.read()
        
        signed_buffer = process_pdf_signature(
            file_bytes, 
            signature_base64,
            position=signature_position,
            all_pages=signature_all_pages
        )
        
        out_p = os.path.join(temp_dir, f"signed_{safe_name(file)}")
        with open(out_p, "wb") as f:
            f.write(signed_buffer.getbuffer())
        
        # Ajouter métadonnées de signature
        from datetime import datetime
        from pikepdf import Pdf, Name, String
        
        pdf = Pdf.open(out_p)
        pdf.doc_info[Name("/Signer")] = String("Utilisateur")
        pdf.doc_info[Name("/SignatureDate")] = String(datetime.now().isoformat())
        pdf.doc_info[Name("/SignaturePosition")] = String(signature_position)
        pdf.save(out_p)
        pdf.close()
            
        return handle_batch_response([out_p], background_tasks, temp_dir)
        
    except Exception as e:
        background_tasks.add_task(cleanup, temp_dir)
        raise HTTPException(500, detail=str(e))


@router.post("/edit/translate")
async def translate_pdf_endpoint(
    background_tasks: BackgroundTasks,
    file: UploadFile = File(...),
    target_lang: str = Form("en"),
    layout: str = Form("layout")
):
    temp_dir = tempfile.mkdtemp()
    try:
        in_p = os.path.join(temp_dir, safe_name(file))
        with open(in_p, "wb") as f:
            shutil.copyfileobj(file.file, f)

        from utils.translate import handle_translation
        
        result_pdf = await handle_translation(in_p, temp_dir, target_lang, layout)

        if result_pdf and os.path.exists(result_pdf):
            background_tasks.add_task(cleanup, temp_dir)
            
            return FileResponse(
                path=result_pdf,
                filename=f"translated_{target_lang}_{safe_name(file)}",
                media_type="application/pdf"
            )
        
        raise Exception("La generation du PDF traduit a echoue.")

    except Exception as e:
        cleanup(temp_dir)
        print(f"Erreur endpoint Traduction: {e}")
        raise HTTPException(500, detail=str(e))

