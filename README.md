# Structura AI

Structura AI extracts structured data from invoices, resumes, receipts, contracts, and general documents. Upload a PDF or try a built-in sample, review and edit the fields, save to history, and export as CSV or JSON.

**Stack:** FastAPI · pdfplumber · Pydantic v2 · SQLAlchemy (SQLite or PostgreSQL) · HTML5 + Tailwind (CDN) + vanilla JS

## Structure
```
structura-ai/
├── app/
│   ├── main.py       # routes, PDF parsing, samples, export
│   ├── llm.py        # Groq/OpenAI + Gemini failover, deterministic mock
│   ├── schemas.py    # Pydantic document schemas and custom fields
│   └── database.py   # SQLAlchemy engine + Document model
├── static/index.html # single-page UI
├── tests/test_extract.py
├── requirements.txt  .env.example  pytest.ini
```

## Setup
```bash
python -m venv .venv && source .venv/bin/activate   # Windows: .venv\Scripts\activate
pip install -r requirements.txt
cp .env.example .env        # without provider keys the deterministic mock is used
uvicorn app.main:app --reload
```
Open http://localhost:8000. Interactive API docs are at `/docs`.

## Extraction modes
| `.env` | Behaviour |
|---|---|
| `LLM_PROVIDER=auto` | Tries Groq's OpenAI-compatible API first, then Gemini on provider errors |
| `OPENAI_API_KEY` | Groq key (`OPENAI_BASE_URL`, default `https://api.groq.com/openai/v1`; model `openai/gpt-oss-20b`) |
| `GEMINI_API_KEY` | Gemini fallback (`GEMINI_MODEL`, default `gemini-2.5-flash`) |
| no usable provider key / `LLM_PROVIDER=mock` | **Mock mode**: deterministic regex extraction, no network |

Set `LLM_PROVIDER=auto|mock|openai|gemini` to choose a mode. Every response is validated with Pydantic before it reaches the UI and includes provider/model/latency metadata plus field-presence status.

The mock extractor works best on simple, line-based text (for example "Invoice No: INV-1", "Total: 2950.00"). Use a real provider for messy layouts.

## Database
SQLite (`docuparse.db`) is used when `DATABASE_URL` is unset. Set `DATABASE_URL` to a Supabase/PostgreSQL connection string to use PostgreSQL. Tables are created on startup. Use Alembic for migrations in production.

## API
| Method | Path | Purpose |
|---|---|---|
| POST | `/api/extract` | multipart: `file` (PDF, ≤10 MB), `doc_type` = `auto` / `invoice` / `resume` / `receipt` / `general`, optional `custom_fields` |
| GET | `/api/samples` | list built-in demo samples |
| POST | `/api/extract/sample/{name}` | extract one built-in demo sample |
| POST | `/api/documents` | save `{filename, doc_type, data}` (201) |
| GET | `/api/documents` | list recent saves |
| GET | `/api/documents/{id}` | fetch one |
| DELETE | `/api/documents/{id}` | delete one |
| GET | `/api/documents/{id}/export?format=csv\|json` | download a saved document |
| POST | `/api/export/{csv\|json}` | download the current (edited) data without saving |

Error codes: 413 file too large, 415 not a PDF, 422 unreadable or no text / invalid data, 502 LLM failure.

## Tests
```bash
pytest -q
```
Tests generate PDFs with ReportLab and use a throwaway SQLite file in mock mode.

## Production notes
- Scanned PDFs need OCR first (not included).
- Add authentication before exposing publicly. The demo includes in-memory IP rate limiting for PDF extraction. Uploaded text is sent to the LLM provider when a key is set.
- The in-memory rate limiter is per process; use a shared store-backed limiter when running multiple production workers.
- Tailwind is loaded from the CDN for simplicity. Build it with the Tailwind CLI for production.
