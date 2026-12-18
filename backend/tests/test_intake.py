import time
from io import BytesIO

import httpx
from docx import Document
from fastapi.testclient import TestClient
from pypdf import PdfWriter

from app.api.intake_routes import _cleanup, _docs
from app.config import Settings
from app.main import create_app


def client(settings=None):
    transport=httpx.MockTransport(lambda req:httpx.Response(200,json={"models":[]}))
    return TestClient(create_app(settings or Settings(),transport=transport))
def docx_data():
    d=Document(); d.add_heading("Heading",1); d.add_paragraph("Data")
    b=BytesIO(); d.save(b); return b.getvalue()
def pdf_data(encrypted=False):
    w=PdfWriter(); w.add_blank_page(width=612,height=792)
    if encrypted: w.encrypt("secret")
    b=BytesIO(); w.write(b); return b.getvalue()
def post(c,name,data,doctype="UNKNOWN"):
    return c.post("/api/documents",data={"document_type":doctype},files={"file":(name,data,"application/octet-stream")})

def test_happy_paths_and_limits():
    c=client()
    for name,data in [("a.docx",docx_data()),("a.pdf",pdf_data()),("a.md",b"# Intro\n\nBody"),("a.txt",b"2 Overview\n\nBody")]:
        r=post(c,name,data); assert r.status_code==200, r.text
        assert r.json()["document_id"] and "blocks" in r.json()["stats"]
    assert c.get("/api/limits").json()["max_pdf_pages"]==30
def test_rejections_and_delete():
    c=client()
    assert post(c,"x.docx",b"plain text").status_code==415
    assert post(c,"x.txt",b"").status_code==422
    assert post(c,"x.docx",b"bad zip").status_code==415
    assert post(c,"x.pdf",pdf_data(True)).status_code==422
    assert post(client(Settings(max_upload_bytes=2)),"x.txt",b"long").status_code==413
    r=post(c,"../escaped.txt",b"safe"); assert r.status_code==200
    d=r.json(); assert ".." not in d["display_name"]
    assert c.get(f"/api/documents/{d['document_id']}").status_code==200
    assert c.delete(f"/api/documents/{d['document_id']}").status_code==204
    assert c.get(f"/api/documents/{d['document_id']}").status_code==404

def test_page_limit_and_ttl_remove_document_directory():
    c=client(Settings(max_pdf_pages=1))
    w=PdfWriter(); w.add_blank_page(width=612,height=792); w.add_blank_page(width=612,height=792)
    b=BytesIO(); w.write(b)
    assert post(c,"two.pdf",b.getvalue()).status_code==422
    created=post(client(),"ttl.txt",b"data").json(); entry=_docs[created["document_id"]]
    directory=entry["directory"]; entry["created"] = time.time()-10
    _cleanup(1)
    assert not directory.exists() and created["document_id"] not in _docs
