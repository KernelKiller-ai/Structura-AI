from enum import Enum
from typing import Any, Optional

from pydantic import BaseModel, Field


class DocType(str, Enum):
    invoice = "invoice"
    resume = "resume"
    contract = "contract"
    receipt = "receipt"
    general = "general"


class LineItem(BaseModel):
    description: str = ""
    quantity: Optional[float] = None
    unit_price: Optional[float] = None
    amount: Optional[float] = None


class InvoiceData(BaseModel):
    vendor_name: Optional[str] = None
    invoice_number: Optional[str] = None
    date: Optional[str] = None
    gstin: Optional[str] = None
    subtotal: Optional[float] = None
    tax_amount: Optional[float] = None
    total_amount: Optional[float] = None
    line_items: list[LineItem] = Field(default_factory=list)


class ResumeData(BaseModel):
    full_name: Optional[str] = None
    email: Optional[str] = None
    phone: Optional[str] = None
    skills: list[str] = Field(default_factory=list)
    years_experience: Optional[float] = None
    education: list[str] = Field(default_factory=list)


class ContractData(BaseModel):
    parties: list[str] = Field(default_factory=list)
    effective_date: Optional[str] = None
    expiration_date: Optional[str] = None
    payment_terms: Optional[str] = None
    key_obligations: list[str] = Field(default_factory=list)


class ReceiptData(BaseModel):
    merchant_name: Optional[str] = None
    receipt_number: Optional[str] = None
    date: Optional[str] = None
    subtotal: Optional[float] = None
    tax_amount: Optional[float] = None
    total_amount: Optional[float] = None
    items: list[dict[str, Any]] = Field(default_factory=list)


class GeneralData(BaseModel):
    document_title: Optional[str] = None
    document_date: Optional[str] = None
    parties: list[str] = Field(default_factory=list)
    key_values: dict[str, Any] = Field(default_factory=dict)
    line_items: list[dict[str, Any]] = Field(default_factory=list)


class PiiRedactionCounts(BaseModel):
    aadhaar: int = 0
    pan: int = 0
    phone: int = 0
    email: int = 0


class ExtractionResponse(BaseModel):
    filename: str
    doc_type: DocType
    mode: str
    pages: int
    data: dict[str, Any]
    custom_fields: list[str] = Field(default_factory=list)
    provider_used: str
    model_used: str
    latency_ms: float
    field_status: dict[str, Any] = Field(default_factory=dict)
    pii_redacted_counts: PiiRedactionCounts = Field(default_factory=PiiRedactionCounts)
    redact_pii: bool = False


SCHEMAS: dict[DocType, type[BaseModel]] = {
    DocType.invoice: InvoiceData,
    DocType.resume: ResumeData,
    DocType.contract: ContractData,
    DocType.receipt: ReceiptData,
    DocType.general: GeneralData,
}


def build_json_schema(doc_type: DocType, custom_fields: list[str] | None = None) -> dict:
    schema = SCHEMAS[doc_type].model_json_schema()
    schema["additionalProperties"] = False
    properties = schema.setdefault("properties", {})
    for field in custom_fields or []:
        properties[field] = {
            "description": f"Extract the value for {field!r}; use null if it is not present.",
            "anyOf": [
                {"type": "string"},
                {"type": "number"},
                {"type": "boolean"},
                {"type": "array"},
                {"type": "object"},
                {"type": "null"},
            ],
        }
    return schema


def validate_data(doc_type: DocType, data: dict, custom_fields: list[str] | None = None) -> dict:
    base = SCHEMAS[doc_type].model_validate(data).model_dump()
    for field in custom_fields or []:
        value = data.get(field)
        if value is not None and not isinstance(value, (str, int, float, bool, list, dict)):
            raise ValueError(f"Invalid value for custom field {field!r}")
        base[field] = value
    return base
