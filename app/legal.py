"""Company and legal page content + dark-mode standalone HTML renderer for Structura AI."""

from html import escape

LEGAL_PAGES: dict[str, dict] = {
    "about": {
        "slug": "about",
        "eyebrow": "Company & Architecture",
        "title": "About & Mission",
        "subtitle": "High-precision document intelligence built from the ground up for zero-retention privacy.",
        "updated": "Effective: 2026 • DPDP Act, 2023 Aligned",
        "sections": [
            {
                "heading": "What Structura AI Does",
                "paragraphs": [
                    "Structura AI transforms unstructured PDFs—including GST tax invoices, technical resumes, purchase orders, receipts, and commercial contracts—into validated, schema-checked JSON and CSV outputs in seconds.",
                    "Our extraction pipeline pairs deterministic structural validation with a resilient dual-LLM failover architecture powered by Groq (primary) and Google Gemini (automatic fallback), ensuring consistent uptime and sub-second latency without brittle template rules.",
                ],
            },
            {
                "heading": "Our Privacy-First Mission",
                "paragraphs": [
                    "Our mission is to automate document workflows for finance, operations, and engineering teams without forcing organizations to surrender custody of sensitive records.",
                    "Instead of retaining customer PDFs or parsed data in cloud buckets or server databases, Structura AI operates on a strict Zero-Retention (Stateless) architecture: every document is parsed exclusively in volatile RAM (io.BytesIO) and immediately discarded once your HTTP response is delivered.",
                ],
            },
            {
                "heading": "Core Engineering Principles",
                "bullets": [
                    "Stateless Execution: Zero server-side file storage, zero database persistence, and automatic memory release after each request.",
                    "Dual-LLM Failover: Automatic routing between Groq and Google Gemini with strict Pydantic schema enforcement.",
                    "Human-in-the-Loop Verification: Side-by-side source preview, field-presence indicators, inline editing, and instant CSV/JSON export.",
                ],
            },
        ],
    },
    "privacy": {
        "slug": "privacy",
        "eyebrow": "Privacy & Data Protection",
        "title": "Privacy Policy",
        "subtitle": "Aligned with India's Digital Personal Data Protection (DPDP) Act, 2023 & DPDP Rules, 2025.",
        "updated": "Last Updated: 2026 • Zero-Retention Policy",
        "sections": [
            {
                "heading": "1. Strict Zero-Retention Policy (Volatile RAM Only)",
                "paragraphs": [
                    "Structura AI is engineered as a stateless processing utility. Uploaded PDF files and extracted JSON/CSV outputs are processed solely in volatile server memory (io.BytesIO) and are never written to disk, object storage, or any server-side database.",
                    "Immediately after your extraction or export HTTP response is returned, all in-memory document buffers and parsed payloads are discarded.",
                ],
            },
            {
                "heading": "2. Client-Side Session History (sessionStorage)",
                "paragraphs": [
                    "Recent extraction history is stored strictly inside your own browser using local sessionStorage. Structura AI servers never receive, index, or retain your extraction history.",
                    "You remain in full control of this local history at all times: it automatically clears when your browser tab closes, or instantly via the one-click \"Clear Session\" button in the workspace.",
                ],
            },
            {
                "heading": "3. Optional In-RAM PII Masking & Encrypted LLM Inference",
                "paragraphs": [
                    "Security Posture: Zero Server Storage • Stateless RAM Processing • Optional In-RAM PII Masking before Encrypted LLM Inference (Groq & Google Gemini).",
                    "When \"Auto-Redact PII in RAM\" is enabled, Structura AI deterministically masks Indian Aadhaar numbers, PAN cards, phone numbers, and email addresses in volatile RAM prior to transmitting any text over encrypted HTTPS/TLS connections to our inference providers (Groq and Google Gemini).",
                    "Data is submitted strictly for real-time structured extraction without model training on your uploaded documents. No personal user accounts, behavioral tracking cookies, third-party ad pixels, or data monetization practices are used.",
                ],
            },
            {
                "heading": "4. DPDP Act, 2023 & DPDP Rules, 2025 Alignment",
                "bullets": [
                    "Data Minimization & Purpose Limitation: Only text required for the requested schema extraction is processed during the active request.",
                    "No Persistent Storage (Instant Erasure): Because no personal data is retained on our servers post-response, there is no server-side data lake at rest to breach or profile.",
                    "Data Principal Control: Users initiate processing voluntarily, inspect outputs locally, and can erase local session history in one click.",
                    "Security Safeguards: Formula-injection sanitization for CSV exports, strict file-type/size validation (10 MB PDF cap), and per-IP rate limiting to protect service integrity.",
                ],
            },
        ],
    },
    "terms": {
        "slug": "terms",
        "eyebrow": "Legal Agreement",
        "title": "Terms & Conditions",
        "subtitle": "Governing lawful access and responsible usage of the Structura AI extraction platform.",
        "updated": "Effective: 2026",
        "sections": [
            {
                "heading": "1. Permitted & Lawful Use",
                "paragraphs": [
                    "You may use Structura AI solely for lawful document parsing, workflow automation, and structured data export. You agree not to upload unlawful, infringing, malicious, or deceptive content.",
                ],
            },
            {
                "heading": "2. Authorization & DPDP Act, 2023 Responsibility",
                "paragraphs": [
                    "Before uploading any document containing personal data, financial records, or third-party confidential information, you represent and warrant that you have lawful authority, explicit consent, or another valid legal basis under India's Digital Personal Data Protection (DPDP) Act, 2023 and applicable laws.",
                    "You act as the Data Fiduciary or authorized processor for documents you submit and remain responsible for compliance with applicable notice and consent obligations toward individuals named in those documents.",
                ],
            },
            {
                "heading": "3. Acceptable Use & Abuse Prevention",
                "bullets": [
                    "No Automated Abuse: You must not bypass, circumvent, or overload API rate limits, deploy abusive scraping bots, or attempt denial-of-service attacks.",
                    "No Malicious Payloads: Uploading malformed binaries disguised as PDFs, exploit payloads, or oversized files intended to disrupt service availability is strictly prohibited.",
                    "API Integrity: Automated integrations must respect published endpoint limits and standard HTTP status codes (including 429 rate-limit responses).",
                ],
            },
            {
                "heading": "4. Service Availability (\"As-Is\" Basis)",
                "paragraphs": [
                    "Structura AI and its underlying AI inference endpoints are provided on an \"as-is\" and \"as-available\" basis without warranties of any kind, whether express or implied, including uninterrupted availability, fitness for a particular purpose, or error-free output.",
                ],
            },
        ],
    },
    "disclaimer": {
        "slug": "disclaimer",
        "eyebrow": "Accuracy & Compliance Notice",
        "title": "Disclaimer",
        "subtitle": "Important guidance on AI-generated outputs and mandatory human verification.",
        "updated": "Effective: 2026",
        "sections": [
            {
                "heading": "1. AI Extraction Accuracy Limitations",
                "paragraphs": [
                    "Structura AI relies on probabilistic large language models (Groq and Google Gemini) and automated PDF text parsing. AI-generated extractions may occasionally contain inaccuracies, omitted line items, misread digits, or schema formatting discrepancies—especially on complex layouts or multi-column tables.",
                ],
            },
            {
                "heading": "2. Mandatory Independent Verification",
                "paragraphs": [
                    "You must independently verify all extracted values—especially financial figures, GST/tax amounts, GSTIN identifiers, invoice totals, dates, contractual obligations, and regulatory disclosures—directly against the original source PDF before relying on them for accounting, tax filing, legal review, audit, or business decisions.",
                ],
            },
            {
                "heading": "3. No Professional Advice or Liability",
                "paragraphs": [
                    "Outputs generated by Structura AI do not constitute financial, tax, accounting, legal, or regulatory compliance advice. Structura AI assumes no liability for losses, penalties, filing errors, or business decisions arising from unverified reliance on automated extractions.",
                ],
            },
        ],
    },
}


def render_legal_page_html(slug: str) -> str:
    """Render a standalone dark-mode HTML page for /about, /privacy, /terms, or /disclaimer."""
    page = LEGAL_PAGES[slug]
    nav_links = [
        ("about", "About & Mission", "/about"),
        ("privacy", "Privacy Policy", "/privacy"),
        ("terms", "Terms & Conditions", "/terms"),
        ("disclaimer", "Disclaimer", "/disclaimer"),
    ]
    nav_html = "\n".join(
        f'<a href="{href}" class="{"text-[#e5eaff] border-b border-[#7c96ff] pb-0.5" if key == slug else "text-[#8e96a7] hover:text-[#e5eaff]"} transition text-xs font-medium">{escape(label)}</a>'
        for key, label, href in nav_links
    )

    sections_html = []
    for section in page["sections"]:
        parts = [f'<h2 class="text-base font-semibold tracking-[-.02em] text-[#eef1f8]">{escape(section["heading"])}</h2>']
        for para in section.get("paragraphs", []):
            parts.append(f'<p class="mt-2.5 text-sm leading-7 text-[#a8b0bf]">{escape(para)}</p>')
        if section.get("bullets"):
            items = "".join(
                f'<li class="flex items-start gap-2.5 text-sm leading-7 text-[#a8b0bf]"><span class="mt-2.5 h-1.5 w-1.5 shrink-0 rounded-full bg-[#42d392]"></span><span>{escape(item)}</span></li>'
                for item in section["bullets"]
            )
            parts.append(f'<ul class="mt-3 space-y-2">{items}</ul>')
        sections_html.append(
            f'<section class="rounded-2xl border border-[#232833] bg-[#10131a]/90 p-6">{"".join(parts)}</section>'
        )

    footer_links_html = "\n".join(
        f'<a href="{href}" class="text-xs text-[#949cad] hover:text-[#e8ebf2] transition">{escape(label)}</a>'
        for _, label, href in nav_links
    )

    return f"""<!doctype html>
<html lang="en">
<head>
<meta charset="utf-8">
<meta name="viewport" content="width=device-width,initial-scale=1">
<meta name="theme-color" content="#090b10">
<link rel="icon" type="image/png" href="/static/icon.png">
<title>{escape(page["title"])} — Structura AI</title>
<script src="https://cdn.tailwindcss.com"></script>
<link rel="preconnect" href="https://fonts.googleapis.com">
<link rel="preconnect" href="https://fonts.gstatic.com" crossorigin>
<link href="https://fonts.googleapis.com/css2?family=Inter:wght@400;500;600;700&family=JetBrains+Mono:wght@400;500&display=swap" rel="stylesheet">
<style>
:root{{color-scheme:dark;--bg:#090b10;--line:#232833}}
body{{font-family:Inter,system-ui,sans-serif;background:var(--bg);color:#e8ebf2}}
.mono{{font-family:"JetBrains Mono",monospace}}
.grid-bg{{background-image:linear-gradient(#ffffff04 1px,transparent 1px),linear-gradient(90deg,#ffffff04 1px,transparent 1px);background-size:34px 34px}}
</style>
</head>
<body class="min-h-screen flex flex-col">
<div class="fixed inset-0 -z-10 grid-bg opacity-40"></div>
<header class="sticky top-0 z-30 border-b border-[#20242d] bg-[#090b10]/90 backdrop-blur-xl">
  <div class="mx-auto flex h-[68px] max-w-[1200px] items-center justify-between gap-4 px-6">
    <a class="flex items-center gap-3" href="/">
      <img src="/static/logo-dark.png" alt="Structura AI" class="h-9 w-auto max-w-[180px] object-contain" onerror="this.hidden=true;this.nextElementSibling.hidden=false">
      <span hidden class="flex items-center gap-2 text-[15px] font-semibold tracking-[-.03em]">Structura <span class="text-[#9badf4]">AI</span></span>
    </a>
    <nav class="hidden items-center gap-5 md:flex" aria-label="Legal navigation">
      {nav_html}
    </nav>
    <a href="/" class="rounded-lg border border-[#2a303d] bg-[#12151c] px-3.5 py-2 text-xs font-medium text-[#d4daea] transition hover:bg-[#1b202a]">← Back to Workspace</a>
  </div>
</header>

<main class="mx-auto w-full max-w-[920px] flex-1 px-6 py-12">
  <div class="mb-8">
    <div class="mb-4 inline-flex flex-wrap items-center gap-2 rounded-full border border-[#263a31] bg-[#0f1914] px-3.5 py-1.5 text-[11px] font-medium text-[#8be0b8]">
      <span class="h-1.5 w-1.5 rounded-full bg-[#42d392]"></span>
      Zero Server Storage • Stateless RAM Processing • Optional In-RAM PII Masking before Encrypted LLM Inference (Groq &amp; Google Gemini)
    </div>
    <p class="mono text-[11px] uppercase tracking-[.15em] text-[#8ea4f5]">{escape(page["eyebrow"])}</p>
    <h1 class="mt-2 text-3xl font-semibold tracking-[-.04em] text-[#f2f4fa] sm:text-4xl">{escape(page["title"])}</h1>
    <p class="mt-3 text-sm leading-6 text-[#9aa2b2]">{escape(page["subtitle"])}</p>
    <p class="mono mt-3 text-[11px] text-[#6d7686]">{escape(page["updated"])}</p>
  </div>

  <div class="space-y-5">
    {"".join(sections_html)}
  </div>
</main>

<footer class="border-t border-[#1e232d] bg-[#090b10]/95">
  <div class="mx-auto flex max-w-[1200px] flex-col gap-4 px-6 py-6 sm:flex-row sm:items-center sm:justify-between">
    <div class="flex flex-wrap items-center gap-3">
      <a href="/" class="flex items-center gap-2 text-xs font-semibold text-[#e6eaf3]">
        <img src="/static/logo-dark.png" alt="Structura AI" class="h-6 w-auto object-contain" onerror="this.hidden=true;this.nextElementSibling.hidden=false">
        <span hidden>Structura <span class="text-[#9badf4]">AI</span></span>
      </a>
      <span class="text-xs text-[#6f7787]">© 2026 Structura AI</span>
      <span class="inline-flex items-center gap-1.5 rounded-full border border-[#263a31] bg-[#0f1914] px-2.5 py-1 text-[10px] font-medium text-[#8be0b8]">
        <span class="h-1.5 w-1.5 rounded-full bg-[#42d392]"></span>
        Zero-Retention Architecture (DPDP Act, 2023 Aligned)
      </span>
    </div>
    <nav class="flex flex-wrap items-center gap-5" aria-label="Footer navigation">
      {footer_links_html}
    </nav>
  </div>
</footer>
</body>
</html>
"""
