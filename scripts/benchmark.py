"""Offline In-RAM throughput, Dual-LLM failover, and memory benchmark for Structura AI.

Measures:
1. Ephemeral in-RAM PDF parsing (pdfplumber + io.BytesIO), PII redaction (app.pii.redact_pii),
   schema validation, and CSV serialization across 1-page, 5-page, and 20-page PDFs.
2. Dual-LLM failover switching latency (simulated primary Groq failure -> Gemini fallback).
3. Peak volatile RAM allocation via tracemalloc while confirming zero disk writes.
"""

from __future__ import annotations

import io
import logging
import os
import sys
import tempfile
import time
import tracemalloc
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

import pdfplumber
from reportlab.pdfgen import canvas

from app import llm
from app.main import to_csv
from app.pii import redact_pii
from app.schemas import DocType, validate_data


def build_synthetic_pdf_bytes(num_pages: int) -> bytes:
    """Generate a synthetic multi-page GST invoice + PII PDF strictly in RAM."""
    buf = io.BytesIO()
    c = canvas.Canvas(buf)
    for page_idx in range(1, num_pages + 1):
        lines = [
            f"NORTHSTAR INDUSTRIAL SUPPLIES - PAGE {page_idx}",
            "TAX INVOICE",
            f"Invoice No: GST-2026-{page_idx:04d}",
            "Date: 18/04/2026",
            "GSTIN: 27AABCU9603R1ZM",
            f"Signatory Aadhaar: 4123 8910 {page_idx:04d}",
            "Signatory PAN: ABCDE1234F",
            "Contact Phone: +91 98765 43210",
            f"Accounts Email: billing.page{page_idx}@northstar.co.in",
            "Precision valve assembly 4 1250.00 5000.00",
            "Stainless steel coupling 10 180.00 1800.00",
            "Subtotal: 6800.00",
            "CGST: 612.00",
            "SGST: 612.00",
            "Total: 8024.00",
        ]
        y = 780
        for line in lines:
            c.drawString(48, y, line)
            y -= 22
        c.showPage()
    c.save()
    data = buf.getvalue()
    buf.close()
    return data


def benchmark_pipeline(label: str, num_pages: int, iterations: int = 3) -> dict:
    """Measure PDF parse + PII redaction + schema validation + CSV export in RAM."""
    pdf_bytes = build_synthetic_pdf_bytes(num_pages)
    parse_times_ms: list[float] = []
    redact_times_ms: list[float] = []
    total_times_ms: list[float] = []
    char_count = 0
    pii_total = 0

    for _ in range(iterations):
        t0 = time.perf_counter()
        stream = io.BytesIO(pdf_bytes)
        try:
            with pdfplumber.open(stream) as pdf:
                text = "\n".join((p.extract_text() or "") for p in pdf.pages)
        finally:
            stream.close()
        t1 = time.perf_counter()

        masked_text, counts = redact_pii(text)
        t2 = time.perf_counter()

        parsed_mock = llm.MOCK[DocType.invoice](masked_text)
        validated = validate_data(DocType.invoice, parsed_mock)
        _csv_out = to_csv(validated)
        t3 = time.perf_counter()

        parse_times_ms.append((t1 - t0) * 1000.0)
        redact_times_ms.append((t2 - t1) * 1000.0)
        total_times_ms.append((t3 - t0) * 1000.0)
        char_count = len(text)
        pii_total = sum(counts.values())

    avg_total_ms = sum(total_times_ms) / iterations
    avg_parse_ms = sum(parse_times_ms) / iterations
    avg_redact_ms = sum(redact_times_ms) / iterations
    pages_per_sec = (num_pages / (avg_total_ms / 1000.0)) if avg_total_ms > 0 else 0.0
    chars_per_sec = (char_count / (avg_redact_ms / 1000.0)) if avg_redact_ms > 0 else 0.0

    return {
        "label": label,
        "pages": num_pages,
        "pdf_kb": len(pdf_bytes) / 1024.0,
        "chars": char_count,
        "pii_masked": pii_total,
        "parse_ms": avg_parse_ms,
        "redact_ms": avg_redact_ms,
        "total_ms": avg_total_ms,
        "pages_per_sec": pages_per_sec,
        "redact_mchars_per_sec": chars_per_sec / 1_000_000.0,
    }


def benchmark_failover(iterations: int = 20) -> dict:
    """Measure Dual-LLM failover switching overhead (Groq error -> Gemini fallback)."""
    os.environ["LLM_PROVIDER"] = "auto"
    os.environ["OPENAI_API_KEY"] = "benchmark-groq-key"
    os.environ["OPENAI_MODEL"] = "openai/gpt-oss-20b"
    os.environ["GEMINI_API_KEY"] = "benchmark-gemini-key"
    os.environ["GEMINI_MODEL"] = "gemini-2.5-flash"

    original_call = llm._call_llm
    sample_text = "TAX INVOICE\nInvoice No: GST-2026-0001\nTotal: 8024.00"
    calls_log: list[str] = []

    def simulated_failover_call(provider: str, doc_type: DocType, text: str, schema: dict) -> dict:
        calls_log.append(provider)
        if provider == "openai":
            raise TimeoutError("Simulated Groq primary timeout")
        return {
            "vendor_name": "NORTHSTAR INDUSTRIAL SUPPLIES",
            "invoice_number": "GST-2026-0001",
            "date": "18/04/2026",
            "gstin": "27AABCU9603R1ZM",
            "subtotal": 6800.0,
            "tax_amount": 1224.0,
            "total_amount": 8024.0,
            "line_items": [],
        }

    latencies_ms: list[float] = []
    used_provider = ""
    prev_disable = logging.root.manager.disable
    logging.disable(logging.CRITICAL)
    try:
        llm._call_llm = simulated_failover_call
        for _ in range(iterations):
            t0 = time.perf_counter()
            _, meta = llm.extract(DocType.invoice, sample_text)
            latencies_ms.append((time.perf_counter() - t0) * 1000.0)
            used_provider = meta["provider_used"]
    finally:
        logging.disable(prev_disable)
        llm._call_llm = original_call

    return {
        "iterations": iterations,
        "avg_switch_ms": sum(latencies_ms) / iterations,
        "min_switch_ms": min(latencies_ms),
        "max_switch_ms": max(latencies_ms),
        "fallback_provider": used_provider,
        "primary_attempts": calls_log.count("openai"),
        "fallback_successes": calls_log.count("gemini"),
    }


def main() -> None:
    orig_cwd = os.getcwd()
    with tempfile.TemporaryDirectory() as tmp_dir:
        os.chdir(tmp_dir)
        tracemalloc.start()

        tiers = [
            benchmark_pipeline("Small  (1p)", 1, iterations=5),
            benchmark_pipeline("Medium (5p)", 5, iterations=3),
            benchmark_pipeline("Large (20p)", 20, iterations=2),
        ]
        failover = benchmark_failover(iterations=20)

        current_bytes, peak_bytes = tracemalloc.get_traced_memory()
        tracemalloc.stop()
        disk_artifacts = list(Path(tmp_dir).iterdir())
        os.chdir(orig_cwd)

    print("=== Structura AI Offline Zero-Retention Benchmark ===")
    print("Mode: Stateless In-RAM (io.BytesIO) | Network: Disabled (Mocked LLM Failover)")
    print()
    print(
        f"{'Tier':<13} {'PDF KB':>8} {'Chars':>8} {'PII':>6} "
        f"{'Parse ms':>10} {'Redact ms':>11} {'Total ms':>10} {'Pages/s':>9}"
    )
    print("-" * 82)
    for row in tiers:
        print(
            f"{row['label']:<13} {row['pdf_kb']:>8.1f} {row['chars']:>8d} {row['pii_masked']:>6d} "
            f"{row['parse_ms']:>10.2f} {row['redact_ms']:>11.3f} {row['total_ms']:>10.2f} "
            f"{row['pages_per_sec']:>9.2f}"
        )
    print()
    print(
        f"Dual-LLM Failover Switching ({failover['iterations']} runs, Groq -> {failover['fallback_provider']}): "
        f"avg={failover['avg_switch_ms']:.3f} ms | min={failover['min_switch_ms']:.3f} ms | "
        f"max={failover['max_switch_ms']:.3f} ms | "
        f"primary_failures={failover['primary_attempts']}, fallback_successes={failover['fallback_successes']}"
    )
    print(
        f"Volatile RAM Footprint (tracemalloc): "
        f"current={current_bytes / (1024 * 1024):.2f} MiB | "
        f"peak={peak_bytes / (1024 * 1024):.2f} MiB"
    )
    print(f"Disk Persistence Check (temp workspace files created): {len(disk_artifacts)}")


if __name__ == "__main__":
    main()
