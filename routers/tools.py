"""Nouveaux outils : rotation, numérotation, en-têtes/pieds, export texte, métadonnées, comparaison, caviardage, formulaires."""
import asyncio
import json
import os
import re
import shutil
import tempfile

from fastapi import APIRouter, BackgroundTasks, Depends, File, Form, HTTPException, UploadFile
from fastapi.encoders import jsonable_encoder

from app.deps import handle_batch_response
from app.validation import safe_name, validate_uploads
from utils.core import cleanup
from utils.tools_extra import pdf_to_text, rotate_pdf, stamp_pdf

router = APIRouter(prefix="/tools", dependencies=[Depends(validate_uploads)])


def _save(upload: UploadFile, temp_dir: str, prefix: str = "") -> str:
    path = os.path.join(temp_dir, prefix + safe_name(upload))
    with open(path, "wb") as f:
        shutil.copyfileobj(upload.file, f)
    return path


async def _run_file_tool(background_tasks, file, fn, out_name="result.pdf"):
    """Sauvegarde l'upload, exécute fn(in_path, out_path) en thread, renvoie le fichier + nettoyage."""
    temp_dir = tempfile.mkdtemp()
    try:
        in_p = _save(file, temp_dir)
        out_p = os.path.join(temp_dir, out_name)
        result = await asyncio.to_thread(fn, in_p, out_p)
        if not result or not os.path.exists(result):
            raise ValueError("Aucun résultat produit (document invalide ou aucune correspondance).")
        return handle_batch_response([result], background_tasks, temp_dir)
    except ValueError as e:
        cleanup(temp_dir)
        raise HTTPException(400, str(e))
    except HTTPException:
        cleanup(temp_dir)
        raise
    except Exception as e:  # noqa: BLE001
        cleanup(temp_dir)
        raise HTTPException(500, f"Échec du traitement : {str(e)[:200]}")


async def _run_json_tool(file, fn):
    temp_dir = tempfile.mkdtemp()
    try:
        in_p = _save(file, temp_dir)
        data = await asyncio.to_thread(fn, in_p, temp_dir)
        return jsonable_encoder(data)
    except ValueError as e:
        raise HTTPException(400, str(e))
    except Exception as e:  # noqa: BLE001
        raise HTTPException(500, f"Échec du traitement : {str(e)[:200]}")
    finally:
        cleanup(temp_dir)


@router.post("/rotate")
async def rotate(background_tasks: BackgroundTasks, file: UploadFile = File(...),
                 angle: int = Form(90), pages: str = Form("all")):
    return await _run_file_tool(background_tasks, file,
                                lambda i, o: rotate_pdf(i, o, angle, pages), "umbrella_rotated.pdf")


@router.post("/page-numbers")
async def page_numbers(background_tasks: BackgroundTasks, file: UploadFile = File(...),
                       template: str = Form("{n}"), position: str = Form("center"), start: int = Form(1)):
    return await _run_file_tool(background_tasks, file,
                                lambda i, o: stamp_pdf(i, o, numbering=template, number_align=position, start=start),
                                "umbrella_numbered.pdf")


@router.post("/header-footer")
async def header_footer(background_tasks: BackgroundTasks, file: UploadFile = File(...),
                        header: str = Form(""), footer: str = Form("")):
    if not header.strip() and not footer.strip():
        raise HTTPException(400, "Renseignez un en-tête et/ou un pied de page.")
    return await _run_file_tool(background_tasks, file,
                                lambda i, o: stamp_pdf(i, o, header=header.strip(), footer=footer.strip()),
                                "umbrella_stamped.pdf")


@router.post("/pdf-to-text")
async def to_text(background_tasks: BackgroundTasks, file: UploadFile = File(...), format: str = Form("txt")):
    return await _run_file_tool(background_tasks, file,
                                lambda i, o: pdf_to_text(i, os.path.dirname(o), format))


@router.post("/metadata/read")
async def metadata_read(file: UploadFile = File(...)):
    from utils.metadata import handle_get_metadata
    return await _run_json_tool(file, handle_get_metadata)


@router.post("/metadata/update")
async def metadata_update(background_tasks: BackgroundTasks, file: UploadFile = File(...), metadata: str = Form(...)):
    from utils.metadata import handle_update_metadata
    try:
        meta = json.loads(metadata)
        if not isinstance(meta, dict):
            raise ValueError
    except ValueError:
        raise HTTPException(400, "`metadata` doit être un objet JSON, ex: {\"Title\": \"Mon doc\"}")
    return await _run_file_tool(background_tasks, file,
                                lambda i, o: handle_update_metadata(i, os.path.dirname(o), meta))


@router.post("/redact")
async def redact(background_tasks: BackgroundTasks, file: UploadFile = File(...),
                 terms: str = Form(""), regex: str = Form("")):
    from utils.redact import handle_redact
    items = [t.strip() for t in re.split(r"[\n,;]+", terms) if t.strip()]
    if not items and not regex.strip():
        raise HTTPException(400, "Indiquez des termes à caviarder ou une expression régulière.")
    if regex.strip():
        try:
            re.compile(regex)
        except re.error:
            raise HTTPException(400, "Expression régulière invalide.")
    return await _run_file_tool(background_tasks, file,
                                lambda i, o: handle_redact(i, os.path.dirname(o), items or None, regex.strip() or None))


@router.post("/forms/extract")
async def forms_extract(file: UploadFile = File(...)):
    from utils.forms import handle_form_extraction
    return await _run_json_tool(file, handle_form_extraction)


@router.post("/compare")
async def compare(file1: UploadFile = File(...), file2: UploadFile = File(...)):
    from utils.compare import handle_compare
    temp_dir = tempfile.mkdtemp()
    try:
        p1, p2 = _save(file1, temp_dir, "a_"), _save(file2, temp_dir, "b_")
        data = await asyncio.to_thread(handle_compare, p1, p2, temp_dir)
        data.pop("diff_pdf", None)  # chemin serveur : non exposé
        return jsonable_encoder(data)
    except Exception as e:  # noqa: BLE001
        raise HTTPException(500, f"Échec de la comparaison : {str(e)[:200]}")
    finally:
        cleanup(temp_dir)
