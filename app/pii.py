"""Deterministic In-RAM PII masking module aligned with India's DPDP Act, 2023.

Masks Indian and global PII strictly in volatile memory before any extracted
document text is transmitted to external LLM inference providers.
"""

import re

# Ordered to prevent partial overlaps (e.g., emails containing digits, 12-digit Aadhaar vs 10-digit phone).
EMAIL_RE = re.compile(r"[a-zA-Z0-9._%+-]+@[a-zA-Z0-9.-]+\.[a-zA-Z]{2,}")
AADHAAR_RE = re.compile(r"\b\d{4}[\s-]?\d{4}[\s-]?\d{4}\b")
PAN_RE = re.compile(r"\b[A-Z]{5}[0-9]{4}[A-Z]\b")
PHONE_RE = re.compile(
    r"(?:\+\d{1,3}[\s-]?(?:\(?\d{2,5}\)?[\s-]?){2,4}\d{2,5}"
    r"|(?:\+91[\s-]?)?[6-9]\d{4}[\s-]?\d{5})\b"
)


def redact_pii(text: str) -> tuple[str, dict[str, int]]:
    """Redact Aadhaar, PAN, phone numbers, and emails in RAM.

    Returns the masked string and per-category redaction counts.
    """
    if not text:
        return text, {"aadhaar": 0, "pan": 0, "phone": 0, "email": 0}

    masked, email_count = EMAIL_RE.subn("[REDACTED_EMAIL]", text)
    masked, aadhaar_count = AADHAAR_RE.subn("[REDACTED_AADHAAR]", masked)
    masked, pan_count = PAN_RE.subn("[REDACTED_PAN]", masked)
    masked, phone_count = PHONE_RE.subn("[REDACTED_PHONE]", masked)

    counts = {
        "aadhaar": aadhaar_count,
        "pan": pan_count,
        "phone": phone_count,
        "email": email_count,
    }
    return masked, counts
