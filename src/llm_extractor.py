"""
LLM-powered field extraction using the Anthropic Claude API.

Strategy
--------
1. Regex runs first (fast, free, deterministic).
2. For any mandatory field still missing after regex, we call Claude
   with a targeted prompt to fill the gap.
3. Claude also returns a confidence score and a normalised description summary.

This "hybrid" approach means:
  - Fast/cheap for well-structured ACORD forms (regex handles them).
  - Accurate for messy free-text FNOLs (LLM fills what regex misses).
  - Every extraction is traceable: extractionMethod = "regex" | "llm" | "hybrid".
"""

from __future__ import annotations

import json
import os
import re
import logging
from typing import Any

logger = logging.getLogger(__name__)

# Fields the LLM should try to recover when regex fails
LLM_TARGET_FIELDS = [
    "policyNumber",
    "policyholderName",
    "incidentDate",
    "incidentTime",
    "incidentLocation",
    "incidentDescription",
    "claimantName",
    "assetType",
    "estimatedDamage",
    "claimType",
    "thirdPartyNames",
    "attachments",
]

_SYSTEM_PROMPT = """You are an expert insurance claims analyst.
Your job is to extract structured fields from a First Notice of Loss (FNOL) document.

Rules:
- Return ONLY a valid JSON object — no preamble, no markdown, no explanation.
- For each field, extract the value EXACTLY as it appears in the document.
- If a field is genuinely absent from the document, use null.
- Never invent or hallucinate values.
- For "estimatedDamage", return only the numeric string (e.g. "18500"), no currency symbols.
- For "incidentDescription", return a clean, complete summary of the accident (max 300 chars).
- For "claimType", infer from context if not explicitly stated (e.g. "Own Damage", "Third Party Liability", "Bodily Injury", "Theft", "Comprehensive").
- Confidence: return a float 0.0–1.0 reflecting how certain you are about your extractions overall.

Return this exact JSON schema:
{
  "policyNumber": string | null,
  "policyholderName": string | null,
  "incidentDate": string | null,
  "incidentTime": string | null,
  "incidentLocation": string | null,
  "incidentDescription": string | null,
  "claimantName": string | null,
  "assetType": string | null,
  "estimatedDamage": string | null,
  "claimType": string | null,
  "thirdPartyNames": string | null,
  "attachments": string | null,
  "confidence": number
}"""


def _call_claude(text: str, missing_fields: list[str]) -> dict[str, Any] | None:
    """
    Call the Anthropic API to extract/refine fields.
    Returns parsed JSON dict or None on failure.
    """
    try:
        import anthropic
    except ImportError:
        logger.warning("anthropic SDK not installed — skipping LLM extraction.")
        return None

    api_key = os.getenv("ANTHROPIC_API_KEY")
    if not api_key:
        logger.warning("ANTHROPIC_API_KEY not set — skipping LLM extraction.")
        return None

    client = anthropic.Anthropic(api_key=api_key)

    missing_note = ""
    if missing_fields:
        missing_note = (
            f"\n\nPay special attention to these fields that could not be "
            f"found by the initial parser: {', '.join(missing_fields)}."
        )

    user_msg = (
        f"Extract the required fields from this FNOL document:{missing_note}\n\n"
        f"---\n{text[:6000]}\n---"  # cap at 6000 chars to save tokens
    )

    try:
        response = client.messages.create(
            model="claude-sonnet-4-20250514",
            max_tokens=1024,
            system=_SYSTEM_PROMPT,
            messages=[{"role": "user", "content": user_msg}],
        )
        raw = response.content[0].text.strip()
        # Strip any accidental markdown fences
        raw = re.sub(r"^```(?:json)?\s*|\s*```$", "", raw, flags=re.MULTILINE).strip()
        return json.loads(raw)
    except Exception as e:
        logger.error(f"LLM extraction failed: {e}")
        return None


def llm_extract(
    text: str,
    regex_fields: dict[str, Any],
    mandatory_fields: list[str],
) -> tuple[dict[str, Any], str, float | None]:
    """
    Hybrid extraction: regex → LLM gap-fill.

    Returns:
        merged_fields   – dict with best values from both passes
        method          – "regex" | "llm" | "hybrid"
        confidence      – float 0–1 from LLM, or None if LLM not called
    """
    # Which mandatory fields are still missing after regex?
    still_missing = [
        f for f in mandatory_fields
        if not regex_fields.get(f)
    ]

    if not still_missing:
        # Regex got everything — no LLM call needed
        return regex_fields, "regex", None

    # Call LLM to fill gaps
    llm_result = _call_claude(text, still_missing)

    if llm_result is None:
        return regex_fields, "regex", None

    confidence: float | None = llm_result.pop("confidence", None)
    merged = dict(regex_fields)  # start from regex base

    llm_filled_count = 0
    for field in LLM_TARGET_FIELDS:
        llm_val = llm_result.get(field)
        regex_val = regex_fields.get(field)

        if llm_val and not regex_val:
            # LLM filled a gap
            merged[field] = llm_val
            llm_filled_count += 1
        elif llm_val and regex_val:
            # Both found something — prefer LLM for description fields, regex for IDs
            if field in ("incidentDescription", "claimType", "policyholderName", "claimantName"):
                merged[field] = llm_val  # LLM is better at free-text
            # else keep regex (more precise for structured IDs/dates)

    method = "hybrid" if llm_filled_count > 0 else "regex"
    return merged, method, confidence
