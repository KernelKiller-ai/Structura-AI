# Structura AI (`KernelKiller-ai/Structura-AI`)

**Zero-Retention (Stateless) PDF-to-JSON/CSV Document Intelligence aligned with India's Digital Personal Data Protection (DPDP) Act, 2023 & DPDP Rules, 2025.**

Structura AI extracts validated, schema-enforced structured data from GST tax invoices, technical resumes, enterprise purchase orders, receipts, and custom documents strictly inside volatile server memory (`io.BytesIO`). Uploaded PDFs and parsed payloads are never written to disk or server databases—and optional **In-RAM PII Masking** redacts Aadhaar numbers, PAN cards, phone numbers, and email addresses *before* encrypted LLM inference.

---

## Key Capabilities

- **Strict Zero-Retention Architecture:** PDFs are read into ephemeral `io.BytesIO` buffers, parsed in volatile RAM, and explicitly closed/discarded in `finally` blocks before the HTTP response completes. Server-side persistence (`/api/documents*`) is hard-disabled (`410 Gone`), and `app/database.py` enforces `STORAGE_ENABLED = False`.
- **In-RAM Local PII Masking (`app/pii.py`):** Deterministic regex pre-filtering masks Aadhaar (`[REDACTED_AADHAAR]`), PAN (`[REDACTED_PAN]`), Indian & international phone numbers (`[REDACTED_PHONE]`), and emails (`[REDACTED_EMAIL]`) in RAM prior to any external LLM call while preserving 15-character GSTINs.
- **Dual-LLM Failover Engine (`app/llm.py`):** Routes extraction through **Groq** (OpenAI-compatible primary, `openai/gpt-oss-20b`, `temperature=0.0`) with automatic sub-10ms switching to **Google Gemini** (`gemini-2.5-flash`, `temperature=0`) on timeout or provider error, plus an offline deterministic regex mock (`LLM_PROVIDER=mock`).
- **Client-Side Ephemeral History & Guided Tour (`static/index.html`):** Browser session history lives exclusively in local `sessionStorage` with a one-click **Clear Session** button, CSV formula-injection sanitization, live PDF preview, inline field editing, **Structura Guide** interactive 5-step tour (EN/HI), and standalone DPDP-aligned company/legal routes (`/about`, `/privacy`, `/terms`, `/disclaimer`).

---

## Architecture Overview & Zero-Retention Data Flow

```mermaid
flowchart LR
    U["Browser Client<br/>(sessionStorage History + PII Toggle)"] -->|"HTTPS Multipart PDF<br/>(max 10 MB, max 15 req/min/IP)"| API["FastAPI Stateless API<br/>(app/main.py)"]
    API -->|"io.BytesIO in Volatile RAM"| PDF["pdfplumber Text Extractor"]
    PDF -->|"pdf_buffer.close() + del raw"| PII{"redact_pii=true?"}
    PII -->|"Yes (O(N) RAM Masking)"| RED["app/pii.py<br/>Aadhaar / PAN / Phone / Email -> [REDACTED_*]"]
    PII -->|"No"| LLM
    RED --> LLM["Dual-LLM Failover (app/llm.py)<br/>HTTPS/TLS · temperature=0.0"]
    LLM -->|"Primary"| GROQ["Groq API (openai/gpt-oss-20b)"]
    GROQ -->|"Timeout / Error"| GEM["Google Gemini (gemini-2.5-flash)"]
    GROQ --> VAL["Pydantic v2 Schema Validation<br/>(app/schemas.py)"]
    GEM --> VAL
    VAL -->|"Stateless JSON Response<br/>Zero Server Disk/DB Writes"| U
```

### Privacy & Encrypted Inference Disclosure
- **Zero Server Storage:** Structura AI maintains no server-side database tables, object buckets, or upload directories. Uploaded PDFs and extracted outputs exist solely in volatile RAM for the lifetime of a single HTTP request.
- **Encrypted External LLM Transit:** When `OPENAI_API_KEY` (Groq) or `GEMINI_API_KEY` (Google Gemini) is configured, extracted text (or PII-masked text when `redact_pii=true`) is transmitted over encrypted **HTTPS/TLS** to the configured inference provider strictly for real-time structured JSON extraction.
- **Offline Mock Mode:** When `LLM_PROVIDER=mock` or no provider keys are set, extraction runs locally via deterministic regex parsers with zero outbound network calls.

---

## Complete API Reference

### Endpoint Summary

| Method | Path | Description | Response Type |
|---|---|---|---|
| `GET` | `/` | Serves the Structura AI single-page web application (`static/index.html`) | `text/html` (`200 OK`) |
| `POST` | `/api/extract` | Stateless PDF upload (`file`, `doc_type`, `custom_fields`, `redact_pii`) -> structured JSON | `application/json` (`200 OK`) |
| `POST` | `/api/export/{fmt}` | Validates edited JSON and streams `csv` or `json` attachment from RAM | `text/csv` / `application/json` (`200 OK`) |
| `GET` | `/api/samples` | Lists built-in demo documents (`gst_invoice`, `software_resume`, `purchase_order`) | `application/json` (`200 OK`) |
| `POST` | `/api/extract/sample/{sample_name}` | Runs stateless extraction on a built-in demo sample (`?redact_pii=bool`) | `application/json` (`200 OK`) |
| `GET` | `/api/health` | Returns engine mode, failover readiness, and DPDP zero-retention status | `application/json` (`200 OK`) |
| `GET` | `/api/legal` | Returns structured JSON payloads for the 4 company/legal sections | `application/json` (`200 OK`) |
| `GET` | `/about` | Standalone dark-mode **About & Mission** page | `text/html` (`200 OK`) |
| `GET` | `/privacy` | Standalone dark-mode **Privacy Policy** (DPDP Act, 2023 & Rules, 2025) | `text/html` (`200 OK`) |
| `GET` | `/terms` | Standalone dark-mode **Terms & Conditions** page | `text/html` (`200 OK`) |
| `GET` | `/disclaimer` | Standalone dark-mode **Disclaimer** page | `text/html` (`200 OK`) |
| `ANY` | `/api/documents` & `/api/documents/{path}` | Disabled server-side persistence endpoints | `application/json` (`410 Gone`) |

### Concrete Request & Response Examples

#### 1. `POST /api/extract` (Multipart PDF Extraction with In-RAM PII Redaction)
**Request:**
```bash
curl -X POST "http://localhost:8000/api/extract" \
  -F "file=@candidate_resume.pdf" \
  -F "doc_type=resume" \
  -F "redact_pii=true" \
  -F 'custom_fields=["notice_period"]'
```

**Response (`200 OK`):**
```json
{
  "filename": "candidate_resume.pdf",
  "doc_type": "resume",
  "mode": "openai",
  "pages": 1,
  "data": {
    "full_name": "Rohan Verma",
    "email": "[REDACTED_EMAIL]",
    "phone": "[REDACTED_PHONE]",
    "skills": ["Python", "FastAPI", "PostgreSQL"],
    "years_experience": 6.0,
    "education": ["B.Tech Computer Science, NIT Patna"],
    "notice_period": "30 days"
  },
  "custom_fields": ["notice_period"],
  "redact_pii": true,
  "pii_redacted_counts": {
    "aadhaar": 1,
    "pan": 1,
    "phone": 1,
    "email": 1
  },
  "provider_used": "groq",
  "model_used": "openai/gpt-oss-20b",
  "latency_ms": 142.85,
  "field_status": {
    "full_name": { "status": "verified", "confidence": null },
    "email": { "status": "verified", "confidence": null },
    "phone": { "status": "verified", "confidence": null },
    "skills": { "status": "verified", "confidence": null },
    "years_experience": { "status": "verified", "confidence": null },
    "education": { "status": "verified", "confidence": null },
    "notice_period": { "status": "verified", "confidence": null }
  }
}
```

#### 2. `POST /api/export/{fmt}` (Stateless CSV / JSON Export)
**Request (`POST /api/export/csv`):**
```json
{
  "doc_type": "invoice",
  "data": {
    "vendor_name": "Acme Traders Pvt Ltd",
    "invoice_number": "INV-2026-001",
    "gstin": "29ABCDE1234F1Z5",
    "total_amount": 2950.0,
    "line_items": [
      { "description": "Widget A", "quantity": 2, "unit_price": 500.0, "amount": 1000.0 }
    ]
  },
  "custom_fields": []
}
```

**Response (`200 OK`, `Content-Type: text/csv`, `Content-Disposition: attachment; filename="invoice-export.csv"`):**
```csv
field,value
vendor_name,Acme Traders Pvt Ltd
invoice_number,INV-2026-001
date,
gstin,29ABCDE1234F1Z5
subtotal,
tax_amount,
total_amount,2950.0

line_items
description,quantity,unit_price,amount
Widget A,2,500.0,1000.0
```
*(Note: Cells starting with `=`, `+`, `-`, `@`, `\t`, or `\r` are automatically prefixed with `'` to prevent CSV formula injection.)*

#### 3. `GET /api/health`
**Response (`200 OK`):**
```json
{
  "status": "ok",
  "llm_mode": "auto",
  "failover_ready": true,
  "zero_retention": true,
  "storage_enabled": false,
  "storage": "stateless",
  "compliance": "DPDP Act, 2023 & DPDP Rules, 2025"
}
```

#### 4. `GET /api/legal` & Standalone Routes (`/about`, `/privacy`, `/terms`, `/disclaimer`)
**Response (`GET /api/legal` -> `200 OK`):**
```json
{
  "about": { "slug": "about", "title": "About & Mission", "sections": ["..."] },
  "privacy": { "slug": "privacy", "title": "Privacy Policy", "sections": ["..."] },
  "terms": { "slug": "terms", "title": "Terms & Conditions", "sections": ["..."] },
  "disclaimer": { "slug": "disclaimer", "title": "Disclaimer", "sections": ["..."] }
}
```
Visiting `/about`, `/privacy`, `/terms`, or `/disclaimer` directly returns `200 OK` server-rendered dark-mode HTML (`text/html`).

#### 5. `ANY /api/documents` (Disabled Persistence)
**Response (`410 Gone`):**
```json
{
  "detail": "Server-side document storage is disabled. Structura AI operates in strict Zero-Retention mode aligned with the DPDP Act, 2023."
}
```

---

## AI Extraction & Prompting Rationale

1. **Single-Shot, Schema-Enforced System Prompting (`temperature=0.0`):**
   - Rather than multi-turn conversational prompts that store chat state and invite prose commentary, `app/llm.py` builds a strict JSON Schema dynamically via Pydantic v2 (`build_json_schema(doc_type, custom_fields)` with `additionalProperties: false`) and runs at `temperature=0.0` (both OpenAI-compatible/Groq and Gemini `responseMimeType: "application/json"`).
   - This eliminates hallucinated markdown wrappers, keeps latency predictable, enforces `null`/`[]` for absent fields (`"Never invent values"`), and ensures every output passes `validate_data()` before reaching the client.
2. **Deterministic In-RAM Regex PII Pre-Filtering (`app/pii.py`):**
   - Running deterministic compiled regular expressions in RAM *before* LLM serialization guarantees $O(N)$ overhead (< 1.5 ms even on 20-page PDFs) with zero probabilistic false negatives on structured identifiers (Aadhaar, PAN, phone, email), and orders patterns (`email -> aadhaar -> pan -> phone`) so 15-character GSTINs (`27AABCU9603R1ZM`) are never misclassified as 10-character PANs.
3. **Dual-LLM Failover (`Groq` -> `Google Gemini 2.5 Flash`):**
   - Relying on a single LLM endpoint creates an availability bottleneck under rate limits or regional timeouts. `LLM_PROVIDER=auto` tries Groq (`openai/gpt-oss-20b`) first for low-latency inference and fails over automatically in-process (~5.6 ms switching overhead) to Google Gemini (`gemini-2.5-flash`) if the primary throws an exception.

---

## 5 Concrete Worked Examples

### 1. Indian B2B GST Invoice
**Raw Input Snippet:**
```text
NORTHSTAR INDUSTRIAL SUPPLIES
TAX INVOICE
Invoice No: GST-2025-0418
Date: 18/04/2025
GSTIN: 27AABCU9603R1ZM
Precision valve assembly 4 1250.00 5000.00
Stainless steel coupling 10 180.00 1800.00
Subtotal: 6800.00
CGST: 612.00
SGST: 612.00
Total: 8024.00
```
**Schema:** `doc_type="invoice"` (default schema)  
**Extracted JSON Output:**
```json
{
  "vendor_name": "NORTHSTAR INDUSTRIAL SUPPLIES",
  "invoice_number": "GST-2025-0418",
  "date": "18/04/2025",
  "gstin": "27AABCU9603R1ZM",
  "subtotal": 6800.0,
  "tax_amount": 612.0,
  "total_amount": 8024.0,
  "line_items": [
    { "description": "Precision valve assembly", "quantity": 4.0, "unit_price": 1250.0, "amount": 5000.0 },
    { "description": "Stainless steel coupling", "quantity": 10.0, "unit_price": 180.0, "amount": 1800.0 }
  ]
}
```

### 2. Technical Software Engineer Resume
**Raw Input Snippet:**
```text
Maya Sharma
Senior Software Engineer
Email: maya.sharma@example.com
Phone: +1 415 555 0184
Skills: Python, FastAPI, PostgreSQL, AWS, React
8 years of experience
Education: M.Tech Computer Science, IIT Delhi
```
**Schema:** `doc_type="resume"` (`redact_pii=false`)  
**Extracted JSON Output:**
```json
{
  "full_name": "Maya Sharma",
  "email": "maya.sharma@example.com",
  "phone": "+1 415 555 0184",
  "skills": ["Python", "FastAPI", "PostgreSQL", "AWS", "React"],
  "years_experience": 8.0,
  "education": ["M.Tech Computer Science, IIT Delhi"]
}
```

### 3. Enterprise Purchase Order (PO)
**Raw Input Snippet:**
```text
PURCHASE ORDER
Order Number: PO-2025-7781
Vendor Name: Alpine Office Systems
Date: 03/06/2025
Delivery Date: 17/06/2025
Total Amount: 3936.00
Deliver to: 55 Market Street, San Francisco, CA
```
**Custom Schema Keys:** `["order_number", "vendor_name", "delivery_date", "total_amount"]` (`doc_type="general"`)  
**Extracted JSON Output:**
```json
{
  "document_title": "PURCHASE ORDER",
  "document_date": "03/06/2025",
  "parties": [],
  "key_values": {
    "Order Number": "PO-2025-7781",
    "Vendor Name": "Alpine Office Systems",
    "Date": "03/06/2025",
    "Delivery Date": "17/06/2025",
    "Total Amount": "3936.00",
    "Deliver to": "55 Market Street, San Francisco, CA"
  },
  "line_items": [],
  "order_number": "PO-2025-7781",
  "vendor_name": "Alpine Office Systems",
  "delivery_date": "17/06/2025",
  "total_amount": "3936.00"
}
```

### 4. Retail Expense Receipt
**Raw Input Snippet:**
```text
BLUE BOTTLE ROASTERS
Receipt No: RCP-90421
Date: 2026-11-12
Subtotal: 420.00
GST: 21.00
Total: 441.00
```
**Schema:** `doc_type="receipt"`  
**Extracted JSON Output:**
```json
{
  "merchant_name": "BLUE BOTTLE ROASTERS",
  "receipt_number": "RCP-90421",
  "date": "2026-11-12",
  "subtotal": 420.0,
  "tax_amount": 21.0,
  "total_amount": 441.0,
  "items": []
}
```

### 5. Custom Schema Extraction with In-RAM PII Redaction Enabled
**Raw Input Snippet:**
```text
VENDOR ONBOARDING KYC
Company: Apex Logistics LLP
GSTIN: 27AABCU9603R1ZM
Aadhaar: 4123 8910 5542
PAN: ABCDE1234F
Phone: +91 98765 43210
Email: compliance@apexlogistics.in
Approval Code: KYC-2026-88
```
**Options:** `doc_type="general"`, `redact_pii=true`, `custom_fields=["Approval Code", "GSTIN"]`  
**Extracted JSON Output + Metadata:**
```json
{
  "data": {
    "document_title": "VENDOR ONBOARDING KYC",
    "document_date": null,
    "parties": [],
    "key_values": {
      "Company": "Apex Logistics LLP",
      "GSTIN": "27AABCU9603R1ZM",
      "Aadhaar": "[REDACTED_AADHAAR]",
      "PAN": "[REDACTED_PAN]",
      "Phone": "[REDACTED_PHONE]",
      "Email": "[REDACTED_EMAIL]",
      "Approval Code": "KYC-2026-88"
    },
    "line_items": [],
    "Approval Code": "KYC-2026-88",
    "GSTIN": "27AABCU9603R1ZM"
  },
  "redact_pii": true,
  "pii_redacted_counts": {
    "aadhaar": 1,
    "pan": 1,
    "phone": 1,
    "email": 1
  }
}
```

---

## Complexity & Performance Benchmarks

### Time & Space Complexity
- **In-RAM PDF Parsing (`pdfplumber` + `io.BytesIO`):** $O(P \cdot T_p)$ time across $P$ pages and $T_p$ PDF stream tokens; $O(B + N)$ volatile memory for raw PDF bytes $B$ (capped at 10 MB) and extracted text length $N$, released immediately after parsing.
- **In-RAM PII Redaction (`app/pii.py`):** $O(N)$ linear single-pass regex substitution across $N$ characters for 4 compiled patterns, $O(N)$ temporary string space.
- **Pydantic Validation & CSV Export:** $O(F + R \cdot C)$ over $F$ top-level fields and $R \times C$ line-item cells.
- **Server-Side Storage:** $O(1)$ space and $O(1)$ disk I/O (zero database writes, zero file persistence).

### Offline Benchmark Output (`scripts/benchmark.py`)
Executed via `.\.venv\Scripts\python.exe -u scripts/benchmark.py` (offline mode with real `pdfplumber` in-RAM PDF parsing, `redact_pii`, Pydantic validation, CSV serialization, simulated Groq -> Gemini failover, and `tracemalloc` memory profiling):

```text
=== Structura AI Offline Zero-Retention Benchmark ===
Mode: Stateless In-RAM (io.BytesIO) | Network: Disabled (Mocked LLM Failover)

Tier            PDF KB    Chars    PII   Parse ms   Redact ms   Total ms   Pages/s
----------------------------------------------------------------------------------
Small  (1p)        1.7      398      4      36.27       0.073      40.33     24.80
Medium (5p)        5.1     1994     20     594.77       0.611     596.97      8.38
Large (20p)       17.6     8001     80    2346.79       1.446    2350.68      8.51

Dual-LLM Failover Switching (20 runs, Groq -> gemini): avg=5.629 ms | min=4.447 ms | max=9.641 ms | primary_failures=20, fallback_successes=20
Volatile RAM Footprint (tracemalloc): current=29.26 MiB | peak=29.27 MiB
Disk Persistence Check (temp workspace files created): 0
```

---

## Local Setup & Verification

```bash
python -m venv .venv
# Windows: .venv\Scripts\activate  |  macOS/Linux: source .venv/bin/activate
pip install -r requirements.txt
cp .env.example .env
uvicorn app.main:app --reload
```

Run the test suite and offline benchmark:
```bash
pytest -q
python scripts/benchmark.py
```
