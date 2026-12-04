import io
import os
import sys

# Variables d'environnement AVANT l'import de l'application
os.environ.update({"ENV": "test", "ADMIN_PASSWORD": "test-admin-pw", "SECRET_KEY": "test-secret",
                   "DEEPSEEK_API_KEY": "", "RATE_POST_PER_MIN": "1000", "RATE_GET_PER_MIN": "1000",
                   "RATE_PER_HOUR": "100000"})
sys.path.insert(0, os.path.dirname(os.path.dirname(__file__)))

import pytest
from fastapi.testclient import TestClient
from pypdf import PdfWriter
from reportlab.pdfgen import canvas

from main import app


@pytest.fixture(scope="session")
def client():
    with TestClient(app) as c:
        yield c


def make_pdf(pages: int = 3) -> bytes:
    w = PdfWriter()
    for _ in range(pages):
        w.add_blank_page(595, 842)
    buf = io.BytesIO()
    w.write(buf)
    return buf.getvalue()


def make_text_pdf(text: str) -> bytes:
    buf = io.BytesIO()
    c = canvas.Canvas(buf)
    y = 800
    for line in text.split("\n"):
        c.drawString(40, y, line)
        y -= 16
    c.save()
    return buf.getvalue()


@pytest.fixture
def pdf_bytes():
    return make_pdf(3)


@pytest.fixture
def unique_ip():
    """IP distincte par test (le rate limiter est par IP)."""
    import uuid
    return {"X-Forwarded-For": f"10.{uuid.uuid4().int % 250}.{uuid.uuid4().int % 250}.{uuid.uuid4().int % 250}"}
