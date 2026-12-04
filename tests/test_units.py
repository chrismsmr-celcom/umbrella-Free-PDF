import asyncio

import pytest
from fastapi import HTTPException

from app import auth
from app.config import settings
from app.middleware import RateLimiter
from app.validation import check_upload, secure_filename
from utils import ai
from utils.tools_extra import parse_pages


def test_secure_filename():
    assert secure_filename("../../etc/passwd") == "passwd"
    assert secure_filename("..\\..\\win.ini") == "win.ini"
    assert secure_filename("") == "upload" and secure_filename(None) == "upload" and secure_filename("...") == "upload"
    assert len(secure_filename("x" * 500 + ".pdf")) <= 125


@pytest.mark.parametrize("name,size,head,status", [
    ("a.pdf", 100, b"%PDF-1.7", None),
    ("a.pdf", 100, b"MZ\x90\x00", 415),
    ("a.pdf", 0, b"", 400),
    ("a.exe", 100, b"MZ", 415),
    ("blob", 100, b"\xff\xd8\xff\xe0", None),
    ("blob", 100, b"garbage", 415),
    ("x.docx", 100, b"PK\x03\x04", None),
    ("x.docx", 100, b"%PDF", 415),
])
def test_check_upload(name, size, head, status):
    if status is None:
        check_upload(name, size, head)
    else:
        with pytest.raises(HTTPException) as e:
            check_upload(name, size, head)
        assert e.value.status_code == status


def test_check_upload_too_large():
    with pytest.raises(HTTPException) as e:
        check_upload("a.pdf", settings.max_file_bytes + 1, b"%PDF-")
    assert e.value.status_code == 413


def test_rate_limiter_windows():
    rl, t = RateLimiter(), 1000.0
    assert all(rl.check("a", "h", 3, 100, t + i) == 0 for i in range(3))
    assert rl.check("a", "h", 3, 100, t + 4) > 0
    assert rl.check("b", "h", 3, 100, t + 4) == 0
    assert rl.check("a", "h", 3, 100, t + 70) == 0


def test_admin_token():
    tok = auth.make_token()
    assert auth.verify_token(tok)
    assert not auth.verify_token(tok[:-2] + "zz")
    assert not auth.verify_token(auth.make_token(-5))


def test_parse_pages():
    assert parse_pages("1,3-5,8", 6) == [0, 2, 3, 4]
    assert parse_pages("all", 3) == [0, 1, 2]
    with pytest.raises(ValueError):
        parse_pages("abc", 3)


def test_ai_offline_roundtrip():
    doc = "Le bureau de Kinshasa ouvrira en 2027 pour accompagner la croissance de la société. " * 6
    assert "Kinshasa" in ai.top_chunks("bureau Kinshasa", doc)[0]
    res = asyncio.run(ai.chat(doc, "Où ouvre le bureau ?"))
    assert res["provider"] == "offline" and "Kinshasa" in res["answer"]
