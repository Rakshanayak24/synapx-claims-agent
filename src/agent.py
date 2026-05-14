"""
Synapx Autonomous Insurance Claims Processing Agent
Hybrid pipeline: Regex → LLM gap-fill → Pydantic validation → Routing

Architecture
------------
  PDF/TXT/raw-text
       │
       ▼
  pdf_reader          ← PyMuPDF / pdfplumber
       │
       ▼
  extractor           ← deterministic regex (fast, free, traceable)
       │
       ▼
  llm_extractor       ← Claude API gap-fill for fields regex missed
       │
       ▼
  ExtractedFields     ← Pydantic model (typed, validated, serialisable)
       │
       ▼
  validator           ← missing-field check + anomaly flags
       │
       ▼
  router              ← priority-ordered rule engine
       │
       ▼
  ClaimResult         ← Pydantic output schema → JSON
"""

from __future__ import annotations

import json
import os
import re
import logging
from typing import Any

from src.extractor import extract_fields_from_text
from src.llm_extractor import llm_extract
from src.validator import validate_fields, MANDATORY_FIELDS
from src.router import route_claim
from src.pdf_reader import read_pdf
from src.models import ExtractedFields, ClaimResult

logger = logging.getLogger(__name__)


def _read_source(source: str) -> str:
    """Read raw text from file path or return as-is if raw text."""
    if source.endswith(".pdf"):
        return read_pdf(source)
    if source.endswith(".txt"):
        with open(source, "r", encoding="utf-8") as f:
            return f.read()
    return source


def _derive_signals(fields: dict[str, Any], text: str) -> dict[str, Any]:
    """Add derived boolean signals (injury/fraud detection)."""
    injury_re = r"\b(injur|bodily|hospital|medical|whiplash|fracture|death|fatal)\b"
    fraud_re  = r"\b(fraud|fraudulent|staged|inconsistent|fabricat|suspicious)\b"

    fields["injuryDetected"] = bool(re.search(injury_re, text, re.IGNORECASE))
    fields["fraudKeywordsDetected"] = bool(re.search(fraud_re, text, re.IGNORECASE))

    if fields["injuryDetected"] and not fields.get("claimType"):
        fields["claimType"] = "injury (inferred)"

    return fields


def _parse_damage_numeric(fields: dict[str, Any]) -> dict[str, Any]:
    raw = fields.get("estimatedDamage")
    if raw:
        try:
            fields["estimatedDamageNumeric"] = float(
                str(raw).replace(",", "").replace("₹", "").replace("$", "").strip()
            )
        except ValueError:
            fields["estimatedDamageNumeric"] = None
    else:
        fields["estimatedDamageNumeric"] = None
    return fields


def process_fnol(source: str, use_llm: bool = True) -> dict[str, Any]:
    """
    Full hybrid pipeline.

    Args:
        source:  Path to PDF/TXT file, or raw FNOL text string.
        use_llm: Set False to force regex-only (useful for testing / offline).

    Returns:
        JSON-serialisable dict matching the assessment brief output schema.
    """
    raw_text = _read_source(source)
    return process_fnol_text(raw_text, use_llm=use_llm)


def process_fnol_text(raw_text: str, use_llm: bool = True) -> dict[str, Any]:
    """
    Core pipeline accepting raw text directly.

    use_llm=True  → hybrid (regex + Claude API gap-fill)
    use_llm=False → regex-only (deterministic, no API key needed)
    """
    # ── 1. Regex extraction ───────────────────────────────────────────────
    regex_fields = extract_fields_from_text(raw_text)

    # ── 2. LLM gap-fill ───────────────────────────────────────────────────
    if use_llm and os.getenv("ANTHROPIC_API_KEY"):
        merged, method, confidence = llm_extract(
            raw_text, regex_fields, MANDATORY_FIELDS
        )
    else:
        merged, method, confidence = regex_fields, "regex", None

    # ── 3. Derived signals + numeric damage ───────────────────────────────
    merged = _derive_signals(merged, raw_text)
    merged = _parse_damage_numeric(merged)
    merged["extractionMethod"] = method
    merged["llmConfidence"] = confidence

    # ── 4. Pydantic validation ────────────────────────────────────────────
    try:
        extracted_model = ExtractedFields(**merged)
    except Exception as e:
        logger.warning(f"Pydantic validation warning: {e}")
        extracted_model = ExtractedFields.model_construct(**merged)

    # ── 5. Missing fields + flags ─────────────────────────────────────────
    missing, flags = validate_fields(extracted_model.to_flat_dict(), raw_text)

    # ── 6. Route ──────────────────────────────────────────────────────────
    route, reasoning = route_claim(extracted_model.to_flat_dict(), missing, flags)

    # ── 7. Validated output ───────────────────────────────────────────────
    result = ClaimResult(
        extractedFields=extracted_model,
        missingFields=missing,
        validationFlags=flags,
        recommendedRoute=route,
        reasoning=reasoning,
    )

    return result.to_output_dict()


if __name__ == "__main__":
    import sys
    logging.basicConfig(level=logging.INFO)

    if len(sys.argv) < 2:
        print("Usage: python -m src.agent <path_to_fnol> [--no-llm]")
        sys.exit(1)

    use_llm = "--no-llm" not in sys.argv
    result = process_fnol(sys.argv[1], use_llm=use_llm)
    print(json.dumps(result, indent=2, ensure_ascii=False))
