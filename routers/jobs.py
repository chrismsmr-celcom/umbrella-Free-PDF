"""Traitements longs en tâche de fond avec suivi de progression : OCR, Office→PDF, traduction, compression."""
import os
import shutil
import tempfile

from fastapi import APIRouter, BackgroundTasks, Depends, File, Form, HTTPException, UploadFile
from fastapi.responses import FileResponse

from app.jobs import job_manager
from app.validation import safe_name, validate_uploads
from utils.watermark import apply_watermark

router = APIRouter(prefix="/jobs", dependencies=[Depends(validate_uploads)])


def _finish(path):
    if path and path.lower().endswith(".pdf"):
        try:
            apply_watermark(path)
        except Exception as e:  # noqa: BLE001
            print(f"⚠️ Watermark: {e}")
    return path


def _tool_ocr(i, d, p):
    from utils.ocr import handle_ocr
    return handle_ocr(i, d, p.get("language", "fra"))  # pas de filigrane (comme la route d'origine)


def _tool_office(i, d, p):
    from utils.office import convert_to_pdf
    return _finish(convert_to_pdf(i, d))


def _tool_compress(i, d, p):
    from utils.compress import handle_compress
    return _finish(handle_compress(i, d, p.get("quality", "medium")))


async def _tool_translate(i, d, p):
    from utils.translate import handle_translation
    return await handle_translation(i, d, p.get("target_lang", "en"), p.get("layout", "layout"))


TOOLS = {
    "ocr": _tool_ocr, "office-to-pdf": _tool_office, "compress": _tool_compress, "translate": _tool_translate,
}


@router.get("")
async def list_tools():
    return {"tools": sorted(TOOLS)}


@router.post("/{tool}", status_code=202)
async def submit(tool: str, file: UploadFile = File(...), language: str = Form("fra"),
                 target_lang: str = Form("en"), layout: str = Form("layout"), quality: str = Form("medium")):
    fn = TOOLS.get(tool)
    if not fn:
        raise HTTPException(404, f"Outil inconnu : {tool}")
    workdir = tempfile.mkdtemp()
    in_p = os.path.join(workdir, safe_name(file))
    with open(in_p, "wb") as f:
        shutil.copyfileobj(file.file, f)
    params = {"language": language, "target_lang": target_lang, "layout": layout, "quality": quality}
    job = job_manager.create(tool, workdir)

    if tool == "translate":
        async def runner():
            return await fn(in_p, workdir, params)
    else:
        def runner():
            return fn(in_p, workdir, params)

    job_manager.launch(job, runner)
    return {**job.public(), "status_url": f"/jobs/status/{job.id}", "result_url": f"/jobs/result/{job.id}"}


@router.get("/status/{job_id}")
async def status(job_id: str):
    job = job_manager.get(job_id)
    if not job:
        raise HTTPException(404, "Tâche introuvable ou expirée")
    return job.public()


@router.get("/result/{job_id}")
async def result(job_id: str, background_tasks: BackgroundTasks):
    job = job_manager.get(job_id)
    if not job:
        raise HTTPException(404, "Tâche introuvable ou expirée")
    if job.status == "failed":
        raise HTTPException(500, job.error or "Échec du traitement")
    if job.status != "completed" or not job.result or not os.path.exists(job.result):
        raise HTTPException(409, "Tâche pas encore terminée")
    ext = os.path.splitext(job.result)[1] or ".bin"
    background_tasks.add_task(job_manager.remove, job_id)
    return FileResponse(job.result, filename=f"umbrella_{job.tool}{ext}")
