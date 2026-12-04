"""Validation des uploads : extension, taille, signature (magic bytes)."""
import os
from typing import Optional

from fastapi import HTTPException, Request

from .config import settings

ALLOWED_EXT = {
    ".pdf", ".jpg", ".jpeg", ".png", ".webp", ".bmp", ".gif", ".tif", ".tiff",
    ".doc", ".docx", ".xls", ".xlsx", ".ppt", ".pptx", ".odt", ".rtf",
    ".html", ".htm", ".txt",
}
OLE = b"\xd0\xcf\x11\xe0\xa1\xb1\x1a\xe1"
ZIP = b"PK\x03\x04"


def secure_filename(filename: Optional[str]) -> str:
    """Nom de fichier sûr : pas de chemin, pas de caractères spéciaux."""
    name = (filename or "").replace("\\", "/").split("/")[-1]
    name = "".join(c if (c.isalnum() or c in "._- ") else "_" for c in name)
    name = name.lstrip(". ").replace("..", "_").rstrip(" .")
    if not name:
        return "upload"
    if len(name) > 120:
        base, ext = os.path.splitext(name)
        name = base[:110] + ext[:10]
    return name


def safe_name(upload) -> str:
    """Nom sûr à partir d'un UploadFile."""
    return secure_filename(getattr(upload, "filename", None))


def sniff(head: bytes) -> Optional[str]:
    """Devine le type réel d'après les premiers octets."""
    if b"%PDF-" in head[:1024]:
        return ".pdf"
    if head.startswith(b"\xff\xd8\xff"):
        return ".jpg"
    if head.startswith(b"\x89PNG\r\n\x1a\n"):
        return ".png"
    if head[:6] in (b"GIF87a", b"GIF89a"):
        return ".gif"
    if head[:4] == b"RIFF" and head[8:12] == b"WEBP":
        return ".webp"
    return None


def matches_signature(ext: str, head: bytes) -> bool:
    if ext == ".pdf":
        return b"%PDF-" in head[:1024]
    if ext in (".jpg", ".jpeg"):
        return head.startswith(b"\xff\xd8\xff")
    if ext == ".png":
        return head.startswith(b"\x89PNG\r\n\x1a\n")
    if ext == ".gif":
        return head[:6] in (b"GIF87a", b"GIF89a")
    if ext == ".webp":
        return head[:4] == b"RIFF" and head[8:12] == b"WEBP"
    if ext == ".bmp":
        return head.startswith(b"BM")
    if ext in (".tif", ".tiff"):
        return head[:4] in (b"II*\x00", b"MM\x00*")
    if ext in (".docx", ".xlsx", ".pptx", ".odt"):
        return head.startswith(ZIP)
    if ext in (".doc", ".xls", ".ppt"):
        return head.startswith(OLE) or head.startswith(ZIP) or head.startswith(b"{\\rtf")
    if ext == ".rtf":
        return head.lstrip().startswith(b"{\\rtf")
    return True  # html / htm / txt


def check_upload(filename: str, size: int, head: bytes) -> None:
    """Lève HTTPException si le fichier est refusé."""
    ext = os.path.splitext(filename or "")[1].lower()
    label = secure_filename(filename)
    if size <= 0:
        raise HTTPException(400, f"Fichier vide : {label}")
    if size > settings.max_file_bytes:
        raise HTTPException(413, f"{label} dépasse {settings.MAX_FILE_MB} Mo")
    if ext not in ALLOWED_EXT:
        if sniff(head) is None:  # pas d'extension (blob) : on se fie au contenu
            raise HTTPException(415, f"Type de fichier non supporté : {label}")
        return
    if not matches_signature(ext, head):
        raise HTTPException(415, f"{label} n'est pas un vrai fichier {ext.upper().lstrip('.')}")


async def validate_uploads(request: Request) -> None:
    """Dépendance FastAPI : valide chaque fichier d'une requête multipart."""
    if not request.headers.get("content-type", "").startswith("multipart/form-data"):
        return
    form = await request.form()
    count = 0
    for _key, up in form.multi_items():
        if not (hasattr(up, "filename") and hasattr(up, "read")):
            continue  # champ texte
        if not up.filename and not getattr(up, "size", 0):
            continue  # input file vide
        count += 1
        if count > settings.MAX_FILES:
            raise HTTPException(400, f"Maximum {settings.MAX_FILES} fichiers par requête")
        size = getattr(up, "size", None)
        if size is None:
            size = len(await up.read())
            await up.seek(0)
        head = await up.read(1024)
        await up.seek(0)
        check_upload(up.filename or "", size, head)
