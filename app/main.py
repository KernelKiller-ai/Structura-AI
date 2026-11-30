import csv
import io
import json
import re
import threading
import time
from collections import deque
from pathlib import Path
from typing import Literal

import pdfplumber
from dotenv import load_dotenv
from fastapi import FastAPI, File, Form, HTTPException, Query, Request, UploadFile
from fastapi.responses import FileResponse, HTMLResponse, Response
from fastapi.staticfiles import StaticFiles
from pydantic import BaseModel, Field, ValidationError

load_dotenv()

from . import llm, pii
from .database import STORAGE_ENABLED, ZERO_RETENTION_MODE
from .legal import LEGAL_PAGES, render_legal_page_html
from .schemas import DocType, validate_data

MAX_BYTES = 10 * 1024 * 1024
STATIC = Path(__file__).resolve().parent.parent / "static"
EXTRACT_RATE_LIMIT = 15
EXTRACT_RATE_WINDOW_SECONDS = 60
_extract_requests: dict[str, deque[float]] = {}
_extract_requests_lock = threading.Lock()

app = FastAPI(title="Structura AI")
app.mount("/static", StaticFiles(directory=STATIC), name="static")


class ExportIn(BaseModel):
    doc_type: DocType
    data: dict
    custom_fields: list[str] = Field(default_factory=list)


SAMPLES = {
    "gst_invoice": {
        "filename": "sample-gst-invoice.pdf",
        "doc_type": DocType.invoice,
        "custom_fields": [],
        "text": (
            "NORTHSTAR INDUSTRIAL SUPPLIES\nTAX INVOICE\nInvoice No: GST-2025-0418\n"
            "Date: 18/04/2025\nGSTIN: 27AABCU9603R1ZM\n"
            "Precision valve assembly 4 1250.00 5000.00\n"
            "Stainless steel coupling 10 180.00 1800.00\n"
            "Subtotal: 6800.00\nCGST: 612.00\nSGST: 612.00\nTotal: 8024.00"
        ),
    },
    "software_resume": {
        "filename": "sample-software-resume.pdf",
        "doc_type": DocType.resume,
        "custom_fields": [],
        "text": (
            "Maya Sharma\nSenior Software Engineer\nEmail: maya.sharma@example.com\n"
            "Phone: +1 415 555 0184\nSkills: Python, FastAPI, PostgreSQL, AWS, React\n"
            "8 years of experience\nEducation: M.Tech Computer Science, IIT Delhi\n"
            "Recent role: Platform Engineer at Acme Cloud, 2021-2025"
        ),
    },
    "purchase_order": {
        "filename": "sample-purchase-order.pdf",
        "doc_type": DocType.general,
        "custom_fields": ["order_number", "vendor_name", "delivery_date", "total_amount"],
        "text": (
            "PURCHASE ORDER\nOrder Number: PO-2025-7781\nVendor Name: Alpine Office Systems\n"
            "Date: 03/06/2025\nDelivery Date: 17/06/2025\n"
            "Ergonomic desk chair 12 249.00 2988.00\nMonitor arm 12 79.00 948.00\n"
            "Total Amount: 3936.00\nDeliver to: 55 Market Street, San Francisco, CA"
        ),
    },
}


def validated(doc_type: DocType, data: dict, custom_fields: list[str] | None = None) -> dict:
    try:
        return validate_data(doc_type, data, custom_fields)
    except (ValidationError, ValueError) as e:
        if isinstance(e, ValueError) and not isinstance(e, ValidationError):
            raise HTTPException(422, str(e))
        raise HTTPException(422, detail=json.loads(e.json()))


def parse_custom_fields(value: str | None) -> list[str]:
    if not value:
        return []
    try:
        parsed = json.loads(value)
    except json.JSONDecodeError:
        parsed = [field.strip() for field in value.split(",") if field.strip()]
    if not isinstance(parsed, list) or not all(isinstance(field, str) for field in parsed):
        raise HTTPException(422, "custom_fields must be a comma-separated string or JSON list.")
    fields = list(dict.fromkeys(field.strip() for field in parsed if field.strip()))
    if len(fields) > 20 or any(not re.fullmatch(r"[A-Za-z][A-Za-z0-9 _-]{0,63}", field) for field in fields):
        raise HTTPException(422, "Custom field names must be valid and limited to 20 fields.")
    return fields


def extract_text(
    doc_type: DocType,
    text: str,
    filename: str,
    pages: int,
    custom_fields: list[str] | None = None,
    pii_redacted_counts: dict[str, int] | None = None,
    redact_pii: bool = False,
) -> dict:
    try:
        result, metadata = llm.extract(doc_type, text, custom_fields)
    except llm.LLMError as e:
        raise HTTPException(502, str(e))
    try:
        data = validate_data(doc_type, result, custom_fields)
    except (ValidationError, ValueError):
        raise HTTPException(502, "The model returned data that does not match the schema.")
    metadata["field_status"] = llm.field_status(data)
    return {
        "filename": filename,
        "doc_type": doc_type.value,
        "mode": metadata.get("mode", metadata["provider_used"]),
        "pages": pages,
        "data": data,
        "custom_fields": custom_fields or [],
        "redact_pii": redact_pii,
        "pii_redacted_counts": pii_redacted_counts or {"aadhaar": 0, "pan": 0, "phone": 0, "email": 0},
        **metadata,
    }


def sanitize_csv_cell(value) -> str:
    text = "" if value is None else str(value)
    if text.startswith(("=", "+", "-", "@", "\t", "\r")):
        return "'" + text
    return text


def to_csv(data: dict) -> str:
    buf = io.StringIO()
    w = csv.writer(buf)
    w.writerow([sanitize_csv_cell("field"), sanitize_csv_cell("value")])
    tables = []
    for k, v in data.items():
        if isinstance(v, list) and v and isinstance(v[0], dict):
            tables.append((k, v))
        elif isinstance(v, list):
            safe_items = [sanitize_csv_cell(item) for item in v]
            w.writerow([sanitize_csv_cell(k), sanitize_csv_cell("; ".join(safe_items))])
        else:
            w.writerow([sanitize_csv_cell(k), sanitize_csv_cell(v)])
    for k, rows in tables:
        cols = list(rows[0])
        w.writerow([])
        w.writerow([sanitize_csv_cell(k)])
        w.writerow([sanitize_csv_cell(col) for col in cols])
        for r in rows:
            w.writerow([sanitize_csv_cell(r.get(c, "")) for c in cols])
    return buf.getvalue()


def sanitize_filename(filename: str) -> str:
    safe = re.sub(r"[^a-zA-Z0-9_.-]", "_", filename)
    return safe.strip("._") or "export"


def file_response(data: dict, fmt: str, name: str) -> Response:
    if fmt == "csv":
        body, mime = to_csv(data), "text/csv"
    else:
        body, mime = json.dumps(data, indent=2, ensure_ascii=False), "application/json"
    safe_name = sanitize_filename(name)
    return Response(
        body,
        media_type=mime,
        headers={"Content-Disposition": f'attachment; filename="{safe_name}.{fmt}"'},
    )


def check_extract_rate_limit(request: Request) -> None:
    client_ip = request.client.host if request.client else "unknown"
    now = time.monotonic()
    with _extract_requests_lock:
        timestamps = _extract_requests.setdefault(client_ip, deque())
        while timestamps and now - timestamps[0] >= EXTRACT_RATE_WINDOW_SECONDS:
            timestamps.popleft()
        if len(timestamps) >= EXTRACT_RATE_LIMIT:
            raise HTTPException(429, "Too many extraction requests. Please try again later.")
        timestamps.append(now)


def reset_extract_rate_limit() -> None:
    with _extract_requests_lock:
        _extract_requests.clear()


@app.get("/")
def index():
    return FileResponse(STATIC / "index.html")


@app.get("/about", response_class=HTMLResponse)
def about_page():
    return HTMLResponse(render_legal_page_html("about"))


@app.get("/privacy", response_class=HTMLResponse)
def privacy_page():
    return HTMLResponse(render_legal_page_html("privacy"))


@app.get("/terms", response_class=HTMLResponse)
def terms_page():
    return HTMLResponse(render_legal_page_html("terms"))


@app.get("/disclaimer", response_class=HTMLResponse)
def disclaimer_page():
    return HTMLResponse(render_legal_page_html("disclaimer"))


@app.get("/api/legal")
def legal_content():
    return LEGAL_PAGES


@app.get("/api/health")
def health():
    return {
        "status": "ok",
        "llm_mode": llm.provider(),
        "failover_ready": llm.failover_ready(),
        "zero_retention": ZERO_RETENTION_MODE,
        "storage_enabled": STORAGE_ENABLED,
        "storage": "stateless",
        "compliance": "DPDP Act, 2023 & DPDP Rules, 2025",
    }


@app.post("/api/extract")
def extract(
    request: Request,
    file: UploadFile = File(...),
    doc_type: str = Form("auto"),
    custom_fields: str | None = Form(None),
    redact_pii: bool = Form(False),
):
    check_extract_rate_limit(request)
    fields = parse_custom_fields(custom_fields)
    name = file.filename or "upload.pdf"
    if not name.lower().endswith(".pdf"):
        file.file.close()
        raise HTTPException(415, "Only PDF files are supported.")
    raw = b""
    try:
        raw = file.file.read(MAX_BYTES + 1)
    finally:
        file.file.close()

    if len(raw) > MAX_BYTES:
        raise HTTPException(413, "File exceeds the 10 MB limit.")
    if not raw.startswith(b"%PDF"):
        raise HTTPException(415, "This file is not a valid PDF.")

    pdf_buffer = io.BytesIO(raw)
    try:
        with pdfplumber.open(pdf_buffer) as pdf:
            pages = len(pdf.pages)
            text = "\n".join((p.extract_text() or "") for p in pdf.pages)
    except Exception:
        raise HTTPException(422, "Could not read this PDF. It may be corrupted or encrypted.")
    finally:
        pdf_buffer.close()
        del raw

    if not text.strip():
        raise HTTPException(422, "No selectable text found. Scanned PDFs need OCR first.")
    pii_counts = {"aadhaar": 0, "pan": 0, "phone": 0, "email": 0}
    if redact_pii:
        text, pii_counts = pii.redact_pii(text)
    if doc_type in ("auto", "custom"):
        selected_type = llm.detect_doc_type(text) if doc_type == "auto" else DocType.general
    else:
        try:
            selected_type = DocType(doc_type)
        except ValueError:
            raise HTTPException(422, "Unsupported document type.")
    return extract_text(
        selected_type,
        text,
        name,
        pages,
        fields,
        pii_redacted_counts=pii_counts,
        redact_pii=redact_pii,
    )


@app.get("/api/samples")
def list_samples():
    return [
        {
            "name": name,
            "filename": sample["filename"],
            "doc_type": sample["doc_type"].value,
            "preview": sample["text"],
        }
        for name, sample in SAMPLES.items()
    ]


@app.post("/api/extract/sample/{sample_name}")
def extract_sample(
    sample_name: str,
    request: Request,
    redact_pii: bool = Query(False),
):
    check_extract_rate_limit(request)
    sample = SAMPLES.get(sample_name)
    if not sample:
        raise HTTPException(404, "Sample document not found.")
    sample_text = sample["text"]
    pii_counts = {"aadhaar": 0, "pan": 0, "phone": 0, "email": 0}
    if redact_pii:
        sample_text, pii_counts = pii.redact_pii(sample_text)
    result = extract_text(
        sample["doc_type"],
        sample_text,
        sample["filename"],
        1,
        sample["custom_fields"],
        pii_redacted_counts=pii_counts,
        redact_pii=redact_pii,
    )
    result["preview"] = sample_text
    return result


@app.api_route("/api/documents", methods=["GET", "POST", "PUT", "PATCH", "DELETE"])
@app.api_route("/api/documents/{path:path}", methods=["GET", "POST", "PUT", "PATCH", "DELETE"])
def disabled_server_storage(path: str = ""):
    raise HTTPException(
        410,
        "Server-side document storage is disabled. Structura AI operates in strict "
        "Zero-Retention mode aligned with the DPDP Act, 2023.",
    )


@app.post("/api/export/{fmt}")
def export_current(fmt: Literal["csv", "json"], body: ExportIn):
    return file_response(
        validated(body.doc_type, body.data, body.custom_fields),
        fmt,
        f"{body.doc_type.value}-export",
    )
