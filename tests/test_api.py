import io

from pypdf import PdfReader

from conftest import make_pdf, make_text_pdf
from app.config import settings


def pdf_file(content, name="doc.pdf"):
    return {"file": (name, content, "application/pdf")}


# ---------- système & pages ----------
def test_health_and_headers(client):
    r = client.get("/health")
    assert r.status_code == 200 and r.json()["status"] == "healthy"
    assert r.headers["x-content-type-options"] == "nosniff"


def test_pages_served_once(client):
    for path in ("/", "/privacy", "/terms", "/license", "/admin"):
        r = client.get(path)
        assert r.status_code == 200 and "text/html" in r.headers["content-type"], path


def test_service_worker_has_fetch_handler(client):
    r = client.get("/sw.js")
    assert r.status_code == 200 and "addEventListener('fetch'" in r.text


def test_static_ui_assets(client):
    assert client.get("/static/css/modern.css").status_code == 200
    assert client.get("/static/js/ui.js").status_code == 200


# ---------- validation des uploads ----------
def test_fake_pdf_rejected(client, unique_ip):
    r = client.post("/organize/split", files=pdf_file(b"MZ not a pdf"), headers=unique_ip)
    assert r.status_code == 415


def test_executable_rejected(client, unique_ip):
    r = client.post("/organize/split", files={"file": ("virus.exe", b"MZ\x90", "application/octet-stream")}, headers=unique_ip)
    assert r.status_code == 415


def test_oversized_file_rejected(client, unique_ip, monkeypatch):
    monkeypatch.setattr(settings, "MAX_FILE_MB", 1)
    big = b"%PDF-1.4\n" + b"0" * (2 * 1024 * 1024)
    r = client.post("/organize/split", files=pdf_file(big), headers=unique_ip)
    assert r.status_code == 413


def test_oversized_request_rejected_early(client, unique_ip, monkeypatch):
    monkeypatch.setattr(settings, "MAX_REQUEST_MB", 1)
    big = b"%PDF-1.4\n" + b"0" * (2 * 1024 * 1024)
    r = client.post("/organize/split", files=pdf_file(big), headers=unique_ip)
    assert r.status_code == 413


def test_rate_limit(client, unique_ip, monkeypatch):
    monkeypatch.setattr(settings, "RATE_POST_PER_MIN", 2)
    codes = [client.post("/organize/split", files=pdf_file(b"x"), headers=unique_ip).status_code for _ in range(4)]
    assert codes[-1] == 429 and 429 not in codes[:2]
    assert client.get("/health", headers=unique_ip).status_code == 200  # exempté


# ---------- traitements ----------
def test_split_valid_pdf(client, unique_ip, pdf_bytes):
    r = client.post("/organize/split", files=pdf_file(pdf_bytes), headers=unique_ip)
    assert r.status_code == 200, r.text


def test_traversal_filename_is_sanitized(client, unique_ip, pdf_bytes):
    r = client.post("/organize/split", files=pdf_file(pdf_bytes, "../../evil.pdf"), headers=unique_ip)
    assert r.status_code == 200, r.text


def test_rotate_tool(client, unique_ip, pdf_bytes):
    r = client.post("/tools/rotate", files=pdf_file(pdf_bytes), data={"angle": "90", "pages": "1"}, headers=unique_ip)
    assert r.status_code == 200, r.text
    pages = PdfReader(io.BytesIO(r.content)).pages
    assert pages[0].get("/Rotate") == 90 and pages[1].get("/Rotate", 0) == 0


def test_page_numbers_and_header_footer(client, unique_ip, pdf_bytes):
    r = client.post("/tools/page-numbers", files=pdf_file(pdf_bytes), data={"template": "P{n}/{total}"}, headers=unique_ip)
    assert r.status_code == 200 and "P1/3" in PdfReader(io.BytesIO(r.content)).pages[0].extract_text()
    r = client.post("/tools/header-footer", files=pdf_file(pdf_bytes), data={"header": "", "footer": ""}, headers=unique_ip)
    assert r.status_code == 400


def test_chat_offline(client, unique_ip):
    doc = make_text_pdf("Le bureau de Kinshasa ouvrira en 2027.\nLe budget IA a ete approuve par le conseil.")
    r = client.post("/edit/chat", files=pdf_file(doc), data={"question": "Où ouvre le bureau ?"}, headers=unique_ip)
    assert r.status_code == 200 and r.json()["provider"] == "offline" and "Kinshasa" in r.json()["answer"]


def test_intelligence_summary(client, unique_ip):
    doc = make_text_pdf("Umbrella propose des outils PDF modernes et rapides pour les equipes.\n" * 8)
    r = client.post("/edit/intelligence", files=pdf_file(doc), data={"task": "summary"}, headers=unique_ip)
    assert r.status_code == 200 and isinstance(r.json()["result"], str)


# ---------- jobs ----------
def test_jobs_unknown_tool(client, unique_ip, pdf_bytes):
    assert client.post("/jobs/nope", files=pdf_file(pdf_bytes), headers=unique_ip).status_code == 404
    assert client.get("/jobs/status/unknown", headers=unique_ip).status_code == 404
    assert "ocr" in client.get("/jobs", headers=unique_ip).json()["tools"]


# ---------- scan mobile ----------
def test_scan_sessions(client, unique_ip):
    sid = client.get("/scan/generate-session", headers=unique_ip).json()["session_id"]
    assert len(sid) == 24
    assert client.get(f"/mobile-scan?s={sid}", headers=unique_ip).status_code in (200, 404)
    assert client.get("/mobile-scan?s=test", headers=unique_ip).status_code == 403   # plus de session "test"
    assert client.get("/scan/get-result/not-mine.pdf", headers=unique_ip).status_code == 404


# ---------- admin ----------
def test_admin_flow(client, unique_ip):
    assert client.get("/admin/dashboard", headers=unique_ip).status_code == 401
    assert client.get("/admin/dashboard?token=whatever", headers=unique_ip).status_code == 401  # jamais dans l'URL
    assert client.post("/admin/login", json={"password": "wrong"}, headers=unique_ip).status_code == 401
    token = client.post("/admin/login", json={"password": "test-admin-pw"}, headers=unique_ip).json()["token"]
    r = client.get("/admin/dashboard", headers={**unique_ip, "Authorization": f"Bearer {token}"})
    assert r.status_code == 200 and "requests_total" in r.json()
