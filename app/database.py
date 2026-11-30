"""Stateless Zero-Retention guard module.

Server-side persistence is intentionally disabled in alignment with India's
Digital Personal Data Protection (DPDP) Act, 2023 and DPDP Rules, 2025.
Uploaded PDFs and extracted outputs are processed strictly in volatile RAM
and are never written to disk or any server-side database.
"""

ZERO_RETENTION_MODE = True
STORAGE_ENABLED = False


def get_db():
    """Reject any attempt to open a server-side database session."""
    raise RuntimeError(
        "Server-side document storage is disabled. "
        "Structura AI operates in strict Zero-Retention (stateless) mode."
    )
