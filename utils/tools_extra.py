"""Nouveaux outils PDF (purs, testables) : rotation, numérotation, en-têtes/pieds, export texte."""
import io
import os
import re
from typing import List, Optional

from pypdf import PdfReader, PdfWriter
from reportlab.lib.colors import Color
from reportlab.pdfgen import canvas


def parse_pages(spec: str, total: int) -> List[int]:
    """'1,3-5,8' -> [0,2,3,4,7] (indices). 'all' ou vide -> toutes. Ignore les pages hors limites."""
    spec = (spec or "all").strip().lower()
    if spec in ("", "all", "tout", "toutes"):
        return list(range(total))
    out = []
    for part in re.split(r"[,\s;]+", spec):
        if not part:
            continue
        m = re.fullmatch(r"(\d+)(?:-(\d+))?", part)
        if not m:
            raise ValueError(f"Spécification de pages invalide : '{part}'")
        a, b = int(m.group(1)), int(m.group(2) or m.group(1))
        out.extend(i - 1 for i in range(min(a, b), max(a, b) + 1) if 1 <= i <= total)
    return sorted(set(out))


def rotate_pdf(src: str, dst: str, angle: int = 90, pages: str = "all") -> str:
    if angle % 90 != 0:
        raise ValueError("L'angle doit être un multiple de 90.")
    reader = PdfReader(src)
    targets = set(parse_pages(pages, len(reader.pages)))
    writer = PdfWriter()
    for i, page in enumerate(reader.pages):
        if i in targets:
            page.rotate(angle % 360)
        writer.add_page(page)
    with open(dst, "wb") as f:
        writer.write(f)
    return dst


def _overlay(width: float, height: float, items: list, font_size: int = 10) -> PdfReader:
    buf = io.BytesIO()
    c = canvas.Canvas(buf, pagesize=(width, height))
    c.setFillColor(Color(0.2, 0.2, 0.2))
    c.setFont("Helvetica", font_size)
    margin = 28
    for text, align, y in items:
        x = {"left": margin, "center": width / 2, "right": width - margin}[align]
        y_pos = y if y >= 0 else height + y
        {"left": c.drawString, "center": c.drawCentredString, "right": c.drawRightString}[align](x, y_pos, text)
    c.save()
    buf.seek(0)
    return PdfReader(buf)


def stamp_pdf(src: str, dst: str, header: str = "", footer: str = "", numbering: Optional[str] = None,
              number_align: str = "center", start: int = 1) -> str:
    """Ajoute en-tête/pied de page et/ou numérotation. numbering : modèle ex. '{n}' ou 'Page {n}/{total}'."""
    if number_align not in ("left", "center", "right"):
        number_align = "center"
    reader = PdfReader(src)
    writer = PdfWriter()
    total = len(reader.pages)
    for i, page in enumerate(reader.pages):
        w, h = float(page.mediabox.width), float(page.mediabox.height)
        items = []
        if header:
            items.append((header[:120], "center", -28))
        footer_text = footer[:120] if footer else ""
        if footer_text:
            items.append((footer_text, "left" if numbering and number_align == "center" else "center", 20))
        if numbering:
            items.append((numbering.replace("{n}", str(i + start)).replace("{total}", str(total + start - 1)),
                          number_align, 20))
        if items:
            page.merge_page(_overlay(w, h, items).pages[0])
        writer.add_page(page)
    with open(dst, "wb") as f:
        writer.write(f)
    return dst


def pdf_to_text(src: str, dst_dir: str, fmt: str = "txt") -> str:
    """Exporte le texte d'un PDF en .txt ou .md (une section par page)."""
    import pdfplumber
    fmt = "md" if fmt == "md" else "txt"
    out = os.path.join(dst_dir, f"umbrella_export.{fmt}")
    parts = []
    with pdfplumber.open(src) as pdf:
        for i, page in enumerate(pdf.pages, 1):
            text = (page.extract_text() or "").strip()
            parts.append(f"## Page {i}\n\n{text}\n" if fmt == "md" else f"--- Page {i} ---\n{text}\n")
    with open(out, "w", encoding="utf-8") as f:
        f.write("\n".join(parts))
    return out
