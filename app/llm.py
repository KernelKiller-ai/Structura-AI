"""LLM service layer: NVIDIA NIM / OpenAI / Gemini, or a deterministic regex-based mock."""
import json
import logging
import os
import re
import time

import httpx
from dotenv import load_dotenv
from openai import OpenAI

from .schemas import DocType, build_json_schema

load_dotenv()
MAX_CHARS = 30000
GENERIC_LLM_ERROR = "Document extraction service failed. Please try again."


class LLMError(Exception):
    pass


def provider() -> str:
    p = os.getenv("LLM_PROVIDER", "").strip().lower()
    if p == "auto":
        return "auto"
    if p == "nvidia":
        if os.getenv("OPENAI_API_KEY") or os.getenv("NVIDIA_API_KEY"):
            return "openai"
        return "mock"
    if p == "openai" and (os.getenv("OPENAI_API_KEY") or os.getenv("NVIDIA_API_KEY")):
        return p
    if p == "gemini" and os.getenv("GEMINI_API_KEY"):
        return p
    if not p:
        return "auto"
    return "mock"


def detect_doc_type(text: str) -> DocType:
    lowered = text.lower()
    if any(term in lowered for term in ("resume", "curriculum vitae", "experience", "education")):
        return DocType.resume
    if any(term in lowered for term in ("receipt", "amount paid", "payment received")):
        return DocType.receipt
    if any(term in lowered for term in ("invoice", "gstin", "tax invoice")):
        return DocType.invoice
    if any(term in lowered for term in ("agreement", "contract", "effective date", "obligations")):
        return DocType.contract
    return DocType.general


def _configured_key(name: str) -> str | None:
    value = os.getenv(name, "").strip()
    if not value or value.lower().startswith(("your_", "your-")):
        return None
    return value


def failover_ready() -> bool:
    return bool(
        (_configured_key("OPENAI_API_KEY") or _configured_key("NVIDIA_API_KEY"))
        and _configured_key("GEMINI_API_KEY")
    )


def compatible_provider_name() -> str:
    base_url = (os.getenv("OPENAI_BASE_URL") or "https://api.groq.com/openai/v1").lower()
    if "groq.com" in base_url:
        return "groq"
    if "nvidia.com" in base_url:
        return "nvidia"
    return "openai"


def field_status(data: dict) -> dict:
    def present(value):
        if value is None or value == "":
            return False
        if isinstance(value, (list, dict)):
            return bool(value)
        return True

    return {
        key: {"status": "verified" if present(value) else "missing", "confidence": None}
        for key, value in data.items()
    }


def extract(
    doc_type: DocType,
    text: str,
    custom_fields: list[str] | None = None,
) -> tuple[dict, dict]:
    mode = provider()
    started = time.perf_counter()
    schema = build_json_schema(doc_type, custom_fields)
    if mode == "mock":
        data = _apply_custom_fields(MOCK[doc_type](text), text, custom_fields)
        used, model = "mock", "deterministic-regex"
    elif mode == "auto":
        openai_key = _configured_key("OPENAI_API_KEY") or _configured_key("NVIDIA_API_KEY")
        gemini_key = _configured_key("GEMINI_API_KEY")
        data = None
        used = model = ""
        if openai_key:
            try:
                data = _call_llm("openai", doc_type, text, schema)
                used, model = compatible_provider_name(), (
                    os.getenv("OPENAI_MODEL") or "openai/gpt-oss-20b"
                )
            except Exception:
                logging.warning(
                    "Primary OpenAI-compatible extraction failed; trying Gemini fallback.",
                    exc_info=True,
                )
        elif gemini_key:
            logging.warning("Primary OpenAI-compatible provider key is missing; using Gemini fallback.")
        if data is None and gemini_key:
            try:
                data = _call_llm("gemini", doc_type, text, schema)
                used, model = "gemini", os.getenv("GEMINI_MODEL") or "gemini-2.5-flash"
            except Exception:
                logging.exception("Fallback LLM extraction error")
                raise LLMError(GENERIC_LLM_ERROR)
        if data is None:
            if not openai_key and not gemini_key:
                data = _apply_custom_fields(MOCK[doc_type](text), text, custom_fields)
                used, model = "mock", "deterministic-regex"
            else:
                raise LLMError(GENERIC_LLM_ERROR)
    else:
        try:
            data = _call_llm(mode, doc_type, text, schema)
            used = compatible_provider_name() if mode == "openai" else mode
            model = (
                os.getenv("OPENAI_MODEL") or "openai/gpt-oss-20b"
                if mode == "openai"
                else os.getenv("GEMINI_MODEL") or "gemini-2.5-flash"
            )
        except Exception:
            logging.exception("LLM extraction error")
            raise LLMError(GENERIC_LLM_ERROR)

    data = _apply_custom_fields(data, text, custom_fields)
    execution_mode = "openai" if used in ("groq", "nvidia", "openai") else used
    return data, {
        "provider_used": used,
        "mode": execution_mode,
        "model_used": model,
        "latency_ms": round((time.perf_counter() - started) * 1000, 2),
        "field_status": field_status(data),
    }


def _call_llm(mode: str, doc_type: DocType, text: str, schema: dict) -> dict:
    system = (
        "Extract structured data from the document. Return ONLY valid raw JSON matching "
        "the requested JSON Schema. Do not use markdown fences, code blocks, or commentary. "
        "Use null for unknown scalars and [] for unknown lists. Never invent values.\n"
        "JSON Schema:\n" + json.dumps(schema)
    )
    user = text[:MAX_CHARS]
    if mode == "openai":
        api_key = _configured_key("OPENAI_API_KEY") or _configured_key("NVIDIA_API_KEY")
        client = OpenAI(
            api_key=api_key,
            base_url=os.getenv("OPENAI_BASE_URL") or "https://api.groq.com/openai/v1",
            timeout=30.0,
        )
        completion = client.chat.completions.create(
            model=os.getenv("OPENAI_MODEL") or "openai/gpt-oss-20b",
            temperature=0.0,
            top_p=0.7,
            max_tokens=1024,
            stream=False,
            messages=[
                {"role": "system", "content": system},
                {"role": "user", "content": user},
            ],
        )
        content = completion.choices[0].message.content or ""
    else:
        with httpx.Client(timeout=60) as c:
            model = os.getenv("GEMINI_MODEL") or "gemini-2.5-flash"
            r = c.post(
                f"https://generativelanguage.googleapis.com/v1beta/models/{model}:generateContent",
                params={"key": os.environ["GEMINI_API_KEY"]},
                json={
                    "systemInstruction": {"parts": [{"text": system}]},
                    "contents": [{"parts": [{"text": user}]}],
                    "generationConfig": {"responseMimeType": "application/json", "temperature": 0},
                },
            )
            r.raise_for_status()
            content = r.json()["candidates"][0]["content"]["parts"][0]["text"]
    match = re.search(r"\{.*\}", content, re.DOTALL)
    if not match:
        raise json.JSONDecodeError("No JSON object found", content, 0)
    return json.loads(match.group(0))


def _apply_custom_fields(data: dict, text: str, custom_fields: list[str] | None) -> dict:
    if not custom_fields:
        return data
    lines = text.splitlines()
    for field in custom_fields:
        if field in data:
            continue
        escaped = r"[\s_-]+".join(re.escape(part) for part in re.split(r"[\s_-]+", field.strip()))
        match = re.search(rf"^\s*{escaped}\s*[:=]\s*(.*?)\s*$", "\n".join(lines), re.I | re.M)
        data[field] = match.group(1).strip() if match else None
    return data


# ---------------- deterministic mock ----------------
DATE = r"(\d{4}-\d{2}-\d{2}|\d{1,2}[-/.]\d{1,2}[-/.]\d{2,4}|\d{1,2}\s+[A-Za-z]+\s+\d{4}|[A-Za-z]+\s+\d{1,2},\s+\d{4})"
NUM = r"([\d,]+(?:\.\d+)?)"


def _find(pattern, text):
    m = re.search(pattern, text, re.I | re.M)
    return m.group(1).strip() if m else None


def _num(s):
    try:
        return float(s.replace(",", "")) if s else None
    except ValueError:
        return None


def _lines(t):
    return [l.strip() for l in t.splitlines() if l.strip()]


def _invoice(t):
    items = []
    for l in _lines(t):
        m = re.match(r"^(.+?)\s+(\d+(?:\.\d+)?)\s+([\d,]+\.\d{2})\s+([\d,]+\.\d{2})$", l)
        if m:
            items.append({"description": m[1], "quantity": float(m[2]),
                          "unit_price": _num(m[3]), "amount": _num(m[4])})
    lines = _lines(t)
    return {
        "vendor_name": lines[0] if lines else None,
        "invoice_number": _find(r"invoice\s*(?:no\.?|number|#)\s*[:\-]?\s*([A-Za-z0-9][\w\-/]*)", t),
        "date": _find(r"^\s*(?:invoice\s+)?date\s*[:\-]?\s*" + DATE, t),
        "gstin": _find(r"\b(\d{2}[A-Z]{5}\d{4}[A-Z][1-9A-Z]Z[0-9A-Z])\b", t.upper()),
        "subtotal": _num(_find(r"^\s*sub\s?-?total\b[^\d\n]*" + NUM, t)),
        "tax_amount": _num(_find(r"^\s*(?:i?gst|cgst|sgst|tax)\b[^\n:]*:\s*[^\d\n]*" + NUM, t)),
        "total_amount": _num(_find(r"^\s*(?:grand\s+)?total\b(?:\s+amount)?[^\d\n]*" + NUM, t)),
        "line_items": items,
    }


DEGREE = r"\b(b\.?tech|m\.?tech|b\.?e\b|b\.?sc|m\.?sc|bca|mca|mba|bachelor|master|ph\.?d|diploma)"


def _resume(t):
    skills = _find(r"^\s*skills?\s*[:\-]\s*(.+)$", t)
    edu = [re.sub(r"^education\s*[:\-]\s*", "", l, flags=re.I)
           for l in _lines(t) if re.search(DEGREE, l, re.I)]
    lines = _lines(t)
    return {
        "full_name": lines[0] if lines else None,
        "email": _find(r"([\w.+-]+@[\w-]+\.[\w.-]+)", t),
        "phone": _find(r"(\+?\d[\d\s\-()]{8,}\d)", t),
        "skills": [s.strip() for s in re.split(r"[,;|•]", skills) if s.strip()] if skills else [],
        "years_experience": _num(_find(r"(\d+(?:\.\d+)?)\+?\s*(?:years|yrs)", t)),
        "education": edu,
    }


def _contract(t):
    m = re.search(r"between\s+(.+?)\s+and\s+(.+?)(?=[.,(\n]|$)", t, re.I)
    obligations = [m2.group(1).strip() for l in _lines(t)
                   if (m2 := re.match(r"^(?:\d+[.)]|[-•*])\s*(.+\bshall\b.+)$", l, re.I))]
    return {
        "parties": [m.group(1).strip(), m.group(2).strip()] if m else [],
        "effective_date": _find(r"effective\s+date\s*[:\-]?\s*" + DATE, t),
        "expiration_date": _find(r"(?:expiration|expiry|termination|end)\s+date\s*[:\-]?\s*" + DATE, t),
        "payment_terms": _find(r"payment\s+terms?\s*[:\-]\s*(.+)$", t),
        "key_obligations": obligations,
    }


def _receipt(t):
    lines = _lines(t)
    return {
        "merchant_name": lines[0] if lines else None,
        "receipt_number": _find(r"(?:receipt|transaction)\s*(?:no\.?|number|#)\s*[:\-]?\s*([\w-]+)", t),
        "date": _find(r"^\s*date\s*[:\-]?\s*" + DATE, t),
        "subtotal": _num(_find(r"^\s*sub\s?-?total\b[^\d\n]*" + NUM, t)),
        "tax_amount": _num(_find(r"^\s*(?:tax|gst)\b[^\n:]*:\s*[^\d\n]*" + NUM, t)),
        "total_amount": _num(_find(r"^\s*(?:grand\s+)?total\b(?:\s+amount)?[^\d\n]*" + NUM, t)),
        "items": [],
    }


def _general(t):
    lines = _lines(t)
    pairs = {}
    for line in lines:
        match = re.match(r"^([^:]{1,80})\s*:\s*(.+)$", line)
        if match:
            pairs[match.group(1).strip()] = match.group(2).strip()
    return {
        "document_title": lines[0] if lines else None,
        "document_date": _find(r"^\s*date\s*[:\-]?\s*" + DATE, t),
        "parties": [],
        "key_values": pairs,
        "line_items": [],
    }


MOCK = {
    DocType.invoice: _invoice,
    DocType.resume: _resume,
    DocType.contract: _contract,
    DocType.receipt: _receipt,
    DocType.general: _general,
}
