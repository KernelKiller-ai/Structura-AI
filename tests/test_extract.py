import html
import io
import os
from pathlib import Path

os.environ["LLM_PROVIDER"] = "mock"

import pytest
from fastapi.testclient import TestClient
from reportlab.pdfgen import canvas

from app import database, llm, pii
from app.main import app, reset_extract_rate_limit
from app.schemas import DocType

INVOICE = ["Acme Traders Pvt Ltd", "Tax Invoice", "Invoice No: INV-2024-001", "Date: 15/01/2025",
           "GSTIN: 29ABCDE1234F1Z5", "Widget A 2 500.00 1000.00", "Service B 1 1500.00 1500.00",
           "Subtotal: 2500.00", "GST (18%): 450.00", "Total: 2950.00"]
RESUME = ["Anurag Kumar", "Email: anurag@example.com", "Phone: +91 98765 43210",
          "Skills: Python, FastAPI, SQL", "6 years of experience",
          "Education: B.Tech Computer Science, NIT Patna"]
CONTRACT = ["Service Agreement", "This Agreement is made between Alpha Corp and Beta LLC.",
            "Effective Date: 01 March 2025", "Expiration Date: 28 February 2026",
            "Payment Terms: Net 30 days from invoice date.",
            "1. The Supplier shall deliver the services monthly.",
            "2. The Client shall pay all invoices on time."]


def make_pdf(lines):
    buf = io.BytesIO()
    c = canvas.Canvas(buf)
    y = 800
    for line in lines:
        c.drawString(50, y, line)
        y -= 20
    c.showPage()
    c.save()
    return buf.getvalue()


@pytest.fixture(scope="module")
def client():
    with TestClient(app) as c:
        yield c


def post_pdf(client, lines, doc_type, name="doc.pdf"):
    return client.post("/api/extract", data={"doc_type": doc_type},
                       files={"file": (name, make_pdf(lines), "application/pdf")})


def test_invoice_extraction(client):
    r = post_pdf(client, INVOICE, "invoice")
    assert r.status_code == 200
    body = r.json()
    d = body["data"]
    assert body["mode"] == "mock"
    assert d["vendor_name"] == "Acme Traders Pvt Ltd"
    assert d["invoice_number"] == "INV-2024-001"
    assert d["gstin"] == "29ABCDE1234F1Z5"
    assert (d["subtotal"], d["tax_amount"], d["total_amount"]) == (2500.0, 450.0, 2950.0)
    assert len(d["line_items"]) == 2 and d["line_items"][0]["amount"] == 1000.0


def test_structura_brand_and_static_assets(client):
    assert app.title == "Structura AI"
    assert client.get("/static/icon.png").status_code == 200
    assert client.get("/static/logo-dark.png").status_code == 200
    assert client.get("/static/logo-light.png").status_code == 200


def test_zero_retention_stateless_mode(client, tmp_path, monkeypatch):
    monkeypatch.chdir(tmp_path)
    assert database.ZERO_RETENTION_MODE is True
    assert database.STORAGE_ENABLED is False
    with pytest.raises(RuntimeError):
        database.get_db()

    health = client.get("/api/health")
    assert health.status_code == 200
    assert health.json()["zero_retention"] is True
    assert health.json()["storage"] == "stateless"

    r = post_pdf(client, INVOICE, "invoice", name="ephemeral.pdf")
    assert r.status_code == 200
    assert r.json()["data"]["invoice_number"] == "INV-2024-001"

    # No database or uploaded file is persisted to disk
    assert list(Path(tmp_path).iterdir()) == []
    assert not Path("test_docuparse.db").exists()


def test_server_side_document_storage_disabled(client):
    payload = {"filename": "inv.pdf", "doc_type": "invoice", "data": {"invoice_number": "INV-1"}}
    assert client.post("/api/documents", json=payload).status_code == 410
    assert client.get("/api/documents").status_code == 410
    assert client.get("/api/documents/1").status_code == 410
    assert client.delete("/api/documents/1").status_code == 410
    assert client.get("/api/documents/1/export").status_code == 410


def test_legal_and_company_routes(client):
    expected = {
        "/about": ("About & Mission", "Groq"),
        "/privacy": ("Privacy Policy", "DPDP"),
        "/terms": ("Terms & Conditions", "DPDP Act, 2023"),
        "/disclaimer": ("Disclaimer", "independently verify"),
    }
    for route, (heading, keyword) in expected.items():
        response = client.get(route)
        assert response.status_code == 200
        assert f">{html.escape(heading)}</h1>" in response.text
        assert keyword in response.text
        assert "© 2026 Structura AI" in response.text

    legal_api = client.get("/api/legal")
    assert legal_api.status_code == 200
    assert set(legal_api.json().keys()) == {"about", "privacy", "terms", "disclaimer"}


def test_index_ui_has_zero_retention_badge_session_storage_and_footer(client):
    response = client.get("/")
    assert response.status_code == 200
    html = response.text
    assert "Zero-Retention • DPDP Act 2023 Compliant • Files Never Stored" in html
    assert "sessionStorage" in html
    assert "Clear Session" in html
    assert "© 2026 Structura AI" in html
    assert "Zero-Retention Architecture (DPDP Act, 2023 Aligned)" in html
    for route in ("/about", "/privacy", "/terms", "/disclaimer"):
        assert f'href="{route}"' in html


def test_resume_extraction(client):
    d = post_pdf(client, RESUME, "resume").json()["data"]
    assert d["full_name"] == "Anurag Kumar"
    assert d["email"] == "anurag@example.com"
    assert d["skills"] == ["Python", "FastAPI", "SQL"]
    assert d["years_experience"] == 6.0
    assert "B.Tech" in d["education"][0]


def test_contract_extraction(client):
    d = post_pdf(client, CONTRACT, "contract").json()["data"]
    assert d["parties"] == ["Alpha Corp", "Beta LLC"]
    assert d["effective_date"] == "01 March 2025"
    assert d["payment_terms"].startswith("Net 30")
    assert len(d["key_obligations"]) == 2


def test_rejects_non_pdf_extension(client):
    r = client.post("/api/extract", data={"doc_type": "invoice"},
                    files={"file": ("a.txt", b"hello", "text/plain")})
    assert r.status_code == 415


def test_rejects_fake_pdf(client):
    r = client.post("/api/extract", data={"doc_type": "invoice"},
                    files={"file": ("a.pdf", b"not a pdf", "application/pdf")})
    assert r.status_code == 415


def test_rejects_oversized_file(client):
    big = b"%PDF-" + b"0" * (10 * 1024 * 1024 + 1)
    r = client.post("/api/extract", data={"doc_type": "invoice"},
                    files={"file": ("big.pdf", big, "application/pdf")})
    assert r.status_code == 413


def test_rejects_pdf_without_text(client):
    assert post_pdf(client, [], "invoice").status_code == 422


def test_rejects_unknown_doc_type(client):
    assert post_pdf(client, INVOICE, "passport").status_code == 422


def test_export_current_edits_and_validation(client):
    body = {"doc_type": "resume", "data": {"full_name": "A B", "skills": ["Go", "Rust"]}}
    r = client.post("/api/export/csv", json=body)
    assert r.status_code == 200 and "skills,Go; Rust" in r.text
    assert client.post("/api/export/json", json=body).json()["full_name"] == "A B"
    bad = {"doc_type": "invoice", "data": {"subtotal": "abc"}}
    assert client.post("/api/export/json", json=bad).status_code == 422


def test_csv_formula_injection_sanitization(client):
    body = {
        "doc_type": "resume",
        "data": {
            "full_name": "=SUM(A1:A2)",
            "skills": ["+cmd", "-2+3", "@SUM(1,2)", "\tTEXT", "\rTEXT"],
        },
    }
    r = client.post("/api/export/csv", json=body)
    assert r.status_code == 200
    assert "'=SUM(A1:A2)" in r.text
    assert "'+cmd" in r.text
    assert "'-2+3" in r.text
    assert "'@SUM(1,2)" in r.text
    assert "'\tTEXT" in r.text
    assert "'\rTEXT" in r.text


def test_export_filename_is_sanitized(client):
    body = {"doc_type": "resume", "data": {"full_name": "A B", "skills": ["Python"]}}
    r = client.post("/api/export/csv", json={"doc_type": "resume", "data": body["data"]})
    assert r.status_code == 200
    assert 'filename="resume-export.csv"' in r.headers["content-disposition"]
    disposition = r.headers["content-disposition"]
    download_name = disposition.split("filename=", 1)[1].strip('"')
    assert ":" not in download_name
    assert "/" not in download_name
    assert " " not in download_name


def test_extract_rate_limit_returns_429(client):
    reset_extract_rate_limit()
    for _ in range(15):
        r = client.post("/api/extract", data={"doc_type": "invoice"},
                        files={"file": ("a.pdf", b"not a pdf", "application/pdf")})
        assert r.status_code == 415
    r = client.post("/api/extract", data={"doc_type": "invoice"},
                    files={"file": ("a.pdf", b"not a pdf", "application/pdf")})
    assert r.status_code == 429


def test_auto_provider_falls_back_from_groq_to_gemini(monkeypatch):
    monkeypatch.setenv("LLM_PROVIDER", "auto")
    monkeypatch.setenv("OPENAI_API_KEY", "groq-test-key")
    monkeypatch.setenv("OPENAI_MODEL", "openai/gpt-oss-20b")
    monkeypatch.setenv("GEMINI_API_KEY", "gemini-test-key")
    monkeypatch.setenv("GEMINI_MODEL", "gemini-2.5-flash")
    calls = []

    def fake_call(provider, doc_type, text, schema):
        calls.append(provider)
        if provider == "openai":
            raise TimeoutError("primary timed out")
        return {"vendor_name": "Acme"}

    monkeypatch.setattr(llm, "_call_llm", fake_call)
    data, metadata = llm.extract(DocType.invoice, "Invoice from Acme")
    assert data["vendor_name"] == "Acme"
    assert calls == ["openai", "gemini"]
    assert metadata["provider_used"] == "gemini"
    assert metadata["model_used"] == "gemini-2.5-flash"
    assert metadata["latency_ms"] >= 0
    assert llm.failover_ready()


def test_auto_provider_skips_primary_without_key(monkeypatch):
    monkeypatch.setenv("LLM_PROVIDER", "auto")
    monkeypatch.delenv("OPENAI_API_KEY", raising=False)
    monkeypatch.delenv("NVIDIA_API_KEY", raising=False)
    monkeypatch.setenv("GEMINI_API_KEY", "gemini-test-key")
    calls = []

    def fake_call(provider, doc_type, text, schema):
        calls.append(provider)
        return {"vendor_name": "Acme"}

    monkeypatch.setattr(llm, "_call_llm", fake_call)
    data, metadata = llm.extract(DocType.invoice, "Invoice from Acme")
    assert data["vendor_name"] == "Acme"
    assert calls == ["gemini"]
    assert metadata["provider_used"] == "gemini"


def test_auto_provider_reports_groq_metadata(monkeypatch):
    monkeypatch.setenv("LLM_PROVIDER", "auto")
    monkeypatch.setenv("OPENAI_API_KEY", "groq-test-key")
    monkeypatch.setenv("OPENAI_BASE_URL", "https://api.groq.com/openai/v1")
    monkeypatch.setenv("OPENAI_MODEL", "openai/gpt-oss-20b")
    monkeypatch.setenv("GEMINI_API_KEY", "gemini-test-key")
    monkeypatch.setattr(llm, "_call_llm", lambda *args: {"vendor_name": "Acme"})
    _, metadata = llm.extract(DocType.invoice, "Invoice from Acme")
    assert metadata["provider_used"] == "groq"
    assert metadata["mode"] == "openai"
    assert metadata["model_used"] == "openai/gpt-oss-20b"


def test_custom_fields_are_extracted(client):
    reset_extract_rate_limit()
    document = make_pdf(["Purchase Order", "PO Number: PO-55", "Ship Date: 12/12/2025"])
    response = client.post(
        "/api/extract",
        data={"doc_type": "general", "custom_fields": '["PO Number", "Ship Date"]'},
        files={"file": ("purchase.pdf", document, "application/pdf")},
    )
    assert response.status_code == 200
    result = response.json()
    assert result["data"]["PO Number"] == "PO-55"
    assert result["data"]["Ship Date"] == "12/12/2025"
    assert result["field_status"]["PO Number"]["status"] == "verified"
    assert result["custom_fields"] == ["PO Number", "Ship Date"]


def test_sample_endpoints_return_extractions(client):
    reset_extract_rate_limit()
    samples = client.get("/api/samples")
    assert samples.status_code == 200
    assert {sample["name"] for sample in samples.json()} == {
        "gst_invoice", "software_resume", "purchase_order"
    }

    result = client.post("/api/extract/sample/purchase_order")
    assert result.status_code == 200
    payload = result.json()
    assert payload["filename"] == "sample-purchase-order.pdf"
    assert payload["data"]["order_number"] == "PO-2025-7781"
    assert "provider_used" in payload and "latency_ms" in payload
    assert client.post("/api/extract/sample/unknown").status_code == 404


def test_pii_redactor_masks_indian_and_global_identifiers():
    raw = (
        "Candidate: Priya Nair\n"
        "Aadhaar: 4123 8910 5542\n"
        "PAN: ABCDE1234F\n"
        "GSTIN: 27AABCU9603R1ZM\n"
        "Phone: +91 98765 43210 | Intl: +1 415 555 0184\n"
        "Email: priya.nair@enterprise.co.in\n"
    )
    masked, counts = pii.redact_pii(raw)
    assert "[REDACTED_AADHAAR]" in masked and "4123 8910 5542" not in masked
    assert "[REDACTED_PAN]" in masked and "ABCDE1234F" not in masked
    assert "[REDACTED_PHONE]" in masked and "98765 43210" not in masked and "415 555 0184" not in masked
    assert "[REDACTED_EMAIL]" in masked and "priya.nair@enterprise.co.in" not in masked
    # Valid 15-char GSTIN must remain intact (not mistaken for 10-char PAN)
    assert "27AABCU9603R1ZM" in masked
    assert counts == {"aadhaar": 1, "pan": 1, "phone": 2, "email": 1}


def test_extract_endpoint_redacts_pii_before_llm_invocation(client, monkeypatch):
    reset_extract_rate_limit()
    seen_texts = []
    original_extract = llm.extract

    def spy_extract(doc_type, text, custom_fields=None):
        seen_texts.append(text)
        return original_extract(doc_type, text, custom_fields)

    monkeypatch.setattr(llm, "extract", spy_extract)

    doc_lines = [
        "Rohan Verma",
        "Aadhaar: 5511-2233-4455",
        "PAN: BNZPM2501F",
        "Phone: +91-9811122233",
        "Email: rohan.verma@acme.in",
        "Skills: Python, FastAPI",
    ]
    pdf_bytes = make_pdf(doc_lines)

    # Toggle ON -> masks in RAM before llm.extract receives text
    res_masked = client.post(
        "/api/extract",
        data={"doc_type": "resume", "redact_pii": "true"},
        files={"file": ("pii_resume.pdf", pdf_bytes, "application/pdf")},
    )
    assert res_masked.status_code == 200
    body_masked = res_masked.json()
    assert body_masked["redact_pii"] is True
    assert body_masked["pii_redacted_counts"] == {"aadhaar": 1, "pan": 1, "phone": 1, "email": 1}
    sent_to_llm = seen_texts[-1]
    assert "5511-2233-4455" not in sent_to_llm
    assert "BNZPM2501F" not in sent_to_llm
    assert "9811122233" not in sent_to_llm
    assert "rohan.verma@acme.in" not in sent_to_llm
    assert "[REDACTED_AADHAAR]" in sent_to_llm
    assert "[REDACTED_PAN]" in sent_to_llm
    assert "[REDACTED_PHONE]" in sent_to_llm
    assert "[REDACTED_EMAIL]" in sent_to_llm

    # Toggle OFF (default) -> raw text preserved and counts are zero
    res_unmasked = client.post(
        "/api/extract",
        data={"doc_type": "resume", "redact_pii": "false"},
        files={"file": ("raw_resume.pdf", pdf_bytes, "application/pdf")},
    )
    assert res_unmasked.status_code == 200
    body_unmasked = res_unmasked.json()
    assert body_unmasked["redact_pii"] is False
    assert body_unmasked["pii_redacted_counts"] == {"aadhaar": 0, "pan": 0, "phone": 0, "email": 0}
    assert "rohan.verma@acme.in" in seen_texts[-1]


def test_pii_ui_toggle_and_privacy_policy_disclosure(client):
    html = client.get("/").text
    assert "Auto-Redact PII in RAM (Aadhaar, PAN, Phone, Email)" in html
    assert 'id="redact-pii"' in html

    privacy = client.get("/privacy").text
    assert "Optional In-RAM PII Masking before Encrypted LLM Inference (Groq &amp; Google Gemini)" in privacy
