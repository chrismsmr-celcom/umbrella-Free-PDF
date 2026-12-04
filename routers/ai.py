"""IA : analyse (résumé / mots-clés) et chat avec le PDF."""
import asyncio
import os
import shutil
import tempfile

from fastapi import APIRouter, Depends, File, Form, HTTPException, UploadFile

from app.validation import safe_name, validate_uploads
from utils import ai as ai_utils
from utils.core import cleanup
from utils.ocr import get_text_content

router = APIRouter(dependencies=[Depends(validate_uploads)])


async def _extract_text(file: UploadFile, max_pages: int) -> str:
    temp_dir = tempfile.mkdtemp()
    try:
        path = os.path.join(temp_dir, safe_name(file))
        with open(path, "wb") as f:
            shutil.copyfileobj(file.file, f)
        return await asyncio.to_thread(get_text_content, path, max_pages)
    finally:
        cleanup(temp_dir)


@router.post("/edit/intelligence")
async def pdf_intelligence(file: UploadFile = File(...), task: str = Form("summary"), custom_prompt: str = Form("")):
    text = await _extract_text(file, 15)
    data = await ai_utils.analyze(text, task, custom_prompt)
    if data.get("status") == "error":
        raise HTTPException(422, data["error"])
    return data


@router.post("/edit/chat")
async def chat_with_pdf(file: UploadFile = File(...), question: str = Form(...)):
    question = question.strip()
    if not question or len(question) > 1000:
        raise HTTPException(400, "Question vide ou trop longue (max 1000 caractères).")
    text = await _extract_text(file, 60)
    if not text.strip():
        raise HTTPException(422, "Aucun texte exploitable dans ce PDF (essayez l'OCR d'abord).")
    return await ai_utils.chat(text, question)
