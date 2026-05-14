"""
Field extraction from FNOL document text.
Uses tightly-scoped regex patterns covering ACORD 2 and generic FNOL layouts.
Label bleed is prevented by anchoring to known field-label boundaries.
"""

from __future__ import annotations

import re
from typing import Any


# ── Helpers ───────────────────────────────────────────────────────────────────

def _clean(value: str) -> str:
    """Strip whitespace and normalise internal runs."""
    return re.sub(r"\s+", " ", value).strip()


def _first_match(text: str, patterns: list[str]) -> str | None:
    for pat in patterns:
        m = re.search(pat, text, re.IGNORECASE | re.MULTILINE)
        if m:
            val = _clean(m.group(1))
            # Reject if the "value" looks like it's actually a field label
            if len(val) < 2:
                continue
            if re.match(r"^(Date|Time|Phone|Email|Address|Name|Policy|Carrier|NAIC|Claim|Asset|VIN|Plate|Make|Model|Year|Estimate|Report|Line)\b", val, re.I):
                continue
            return val
    return None


def _name_value(text: str, label: str, max_len: int = 60) -> str | None:
    """
    Extract the value after a label like 'Label: value' or 'Label\nvalue'.
    Rejects values that look like labels themselves.
    """
    pat = rf"(?:^|\n){re.escape(label)}\s*[:\-]?\s*(.{{3,{max_len}}})(?:\n|$)"
    m = re.search(pat, text, re.IGNORECASE)
    if m:
        val = _clean(m.group(1))
        if val and not re.match(r"^(Date|Time|Phone|Email|Address|Mailing)\b", val, re.I):
            return val
    return None


# ── Pattern registry ──────────────────────────────────────────────────────────

_PATTERNS: dict[str, list[str]] = {
    # Policy ──────────────────────────────────────────────────────────────────
    "policyNumber": [
        r"Policy\s*Number\s*[:\-]\s*([A-Z0-9][A-Z0-9\-\/]{3,19})\b",
        r"POLICY\s*NUMBER\s*[:\-]\s*([A-Z0-9][A-Z0-9\-\/]{3,19})\b",
        r"Policy\s*#\s*[:\-]\s*([A-Z0-9][A-Z0-9\-\/]{3,19})\b",
    ],
    "policyholderName": [
        # "Policyholder Name: John Smith" (on same line)
        r"Policyholder\s+Name\s*[:\-]\s*([A-Za-z][A-Za-z ',\.]{2,55}?)(?:\n|$)",
        # "Name of Insured: John Smith"
        r"Name\s+of\s+Insured\s*[:\-]\s*([A-Za-z][A-Za-z ',\.]{2,55}?)(?:\n|$)",
        # "Insured Name: John Smith"
        r"Insured\s+Name\s*[:\-]\s*([A-Za-z][A-Za-z ',\.]{2,55}?)(?:\n|$)",
        # Block header then name on next line: "NAME OF INSURED\nJohn Smith\n"
        r"NAME\s+OF\s+INSURED[^\n]*\n([A-Za-z][A-Za-z ',\.]{2,55})\n",
    ],
    "effectiveDateStart": [
        r"Effective\s+Date\s*[:\-]\s*(\d{1,2}[/\-]\d{1,2}[/\-]\d{2,4})",
        r"Policy\s+Start\s*[:\-]\s*(\d{1,2}[/\-]\d{1,2}[/\-]\d{2,4})",
        r"Coverage\s+From\s*[:\-]\s*(\d{1,2}[/\-]\d{1,2}[/\-]\d{2,4})",
    ],
    "effectiveDateEnd": [
        r"Expir(?:ation|y)\s+Date\s*[:\-]\s*(\d{1,2}[/\-]\d{1,2}[/\-]\d{2,4})",
        r"Policy\s+End\s*[:\-]\s*(\d{1,2}[/\-]\d{1,2}[/\-]\d{2,4})",
        r"Coverage\s+To\s*[:\-]\s*(\d{1,2}[/\-]\d{1,2}[/\-]\d{2,4})",
    ],

    # Incident ────────────────────────────────────────────────────────────────
    "incidentDate": [
        r"Date\s+of\s+Loss\s*[:\-]\s*(\d{1,2}[/\-]\d{1,2}[/\-]\d{2,4})",
        r"DATE\s+OF\s+LOSS\s*[:\-]\s*(\d{1,2}[/\-]\d{1,2}[/\-]\d{2,4})",
        r"Incident\s+Date\s*[:\-]\s*(\d{1,2}[/\-]\d{1,2}[/\-]\d{2,4})",
        r"Accident\s+Date\s*[:\-]\s*(\d{1,2}[/\-]\d{1,2}[/\-]\d{2,4})",
        r"Loss\s+Date\s*[:\-]\s*(\d{1,2}[/\-]\d{1,2}[/\-]\d{2,4})",
        r"Date\s+of\s+Loss\s*[:\-]\s*(\d{1,2}[/\-]\d{1,2}[/\-]\d{2,4})",
    ],
    "incidentTime": [
        r"Time\s*[:\-]\s*(\d{1,2}:\d{2}\s*(?:AM|PM|am|pm))",
        r"TIME\s*[:\-]\s*(\d{1,2}:\d{2}\s*(?:AM|PM|am|pm))",
        r"Time\s*[:\-]\s*(\d{1,2}:\d{2})",
    ],
    "incidentLocation": [
        r"Location\s+of\s+Loss\s*[:\-]\s*([^\n]{5,120})",
        r"LOCATION\s+OF\s+LOSS\s*[:\-]\s*([^\n]{5,120})",
        r"Incident\s+Location\s*[:\-]\s*([^\n]{5,120})",
    ],
    "incidentDescription": [
        # Multi-line: capture up to 4 lines after the label
        r"Description\s+of\s+Accident\s*[:\-]\s*((?:[^\n]+\n?){1,4})",
        r"DESCRIPTION\s+OF\s+ACCIDENT\s*[:\-]\s*((?:[^\n]+\n?){1,4})",
        r"Description\s+of\s+(?:Loss|Incident)\s*[:\-]\s*((?:[^\n]+\n?){1,4})",
        r"Description\s*[:\-]\s*((?:[^\n]+\n?){1,4})",
        r"Summary\s*[:\-]\s*([^\n]{10,300})",
    ],

    # Involved parties ────────────────────────────────────────────────────────
    "claimantName": [
        # Explicit claimant field
        r"Claimant\s*[:\-]\s*([A-Za-z][A-Za-z \',\.]{2,55}?)(?:\n|$)",
        r"Claimant\s+Name\s*[:\-]\s*([A-Za-z][A-Za-z \',\.]{2,55}?)(?:\n|$)",
        r"Injured\s+(?:Person|Party)\s*[:\-]\s*([A-Za-z][A-Za-z \',\.]{2,55}?)(?:\n|$)",
        # ACORD forms: "Name of Insured" = claimant on own-damage claims
        r"Name\s+of\s+Insured\s*[:\-]\s*([A-Za-z][A-Za-z \',\.]{2,55}?)(?:\n|$)",
        # Owner fallback for ACORD 2 layout
        r"Owner.{0,4}Name\s+and\s+Address\s*[:\-]\s*([A-Za-z][A-Za-z \',\.]{2,55}?)(?:\s*\(|,|\n|$)",
    ],
    "thirdPartyNames": [
        r"Third\s+Party\s*[:\-]\s*([^\n]{3,80})",
        r"Other\s+Party\s*[:\-]\s*([^\n]{3,80})",
        r"Other\s+Driver\s*[:\-]\s*([^\n]{3,80})",
    ],
    "contactPhone": [
        r"(?:Primary\s+)?Phone\s*(?:#|Number)?\s*[:\-]\s*(\d[\d\s\-\(\)]{7,14}\d)",
        r"Tel(?:ephone)?\s*[:\-]\s*(\d[\d\s\-\(\)]{7,14}\d)",
    ],
    "contactEmail": [
        r"E-?[Mm]ail\s*(?:Address)?\s*[:\-]\s*([\w.\-]+@[\w.\-]+\.\w{2,})",
    ],

    # Asset ───────────────────────────────────────────────────────────────────
    "assetType": [
        r"Asset\s+Type\s*[:\-]\s*([^\n,]{2,40})",
        r"Body\s+Type\s*[:\-]\s*([^\n,]{2,40})",
        r"Vehicle\s+Type\s*[:\-]\s*([^\n,]{2,40})",
        r"Line\s+of\s+Business\s*[:\-]\s*([^\n,]{2,40})",
    ],
    "assetId": [
        r"V\.?I\.?N\.?\s*[:\-]\s*([A-HJ-NPR-Z0-9]{17})",
        r"\bVIN\s*[:\-]\s*([A-HJ-NPR-Z0-9]{17})",
        r"Asset\s+ID\s*[:\-]\s*([A-Z0-9\-]{4,20})",
        r"Plate\s*Number\s*[:\-]\s*([A-Z0-9]{2,10}[A-Z0-9 ]{0,5})",
        r"PLATE\s+NUMBER\s*[:\-]\s*([A-Z0-9]{2,10}[A-Z0-9 ]{0,5})",
    ],
    "assetMake": [
        r"(?:Vehicle\s+)?Make\s*[:\-]\s*([A-Za-z][A-Za-z &\-]{1,25}?)(?:\s+Model|\s+Year|\n|$)",
        r"\bMAKE\s*[:\-]\s*([A-Za-z][A-Za-z &\-]{1,25}?)(?:\s+Model|\s+Year|\n|$)",
    ],
    "assetModel": [
        r"(?:Vehicle\s+)?Model\s*[:\-]\s*([A-Za-z0-9][A-Za-z0-9 \-\.]{1,30}?)(?:\s+Year|\n|$)",
        r"\bMODEL\s*[:\-]\s*([A-Za-z0-9][A-Za-z0-9 \-\.]{1,30}?)(?:\s+Year|\n|$)",
    ],
    "assetYear": [
        r"(?:Vehicle\s+)?Year\s*[:\-]\s*((19|20)\d{2})\b",
        r"\bYEAR\s*[:\-]\s*((19|20)\d{2})\b",
    ],
    "estimatedDamage": [
        r"Estimate\s*(?:d\s*)?(?:Amount|Damage)\s*[:\-]\s*(?:USD|Rs\.?|₹|\$|INR)?\s*([\d,]+(?:\.\d{1,2})?)",
        r"Damage\s+Estimate\s*[:\-]\s*(?:USD|Rs\.?|₹|\$|INR)?\s*([\d,]+(?:\.\d{1,2})?)",
        r"ESTIMATE\s+AMOUNT\s*[:\-]\s*(?:USD|Rs\.?|₹|\$|INR)?\s*([\d,]+(?:\.\d{1,2})?)",
        r"(?:USD|Rs\.?|₹|\$|INR)\s*([\d,]+(?:\.\d{1,2})?)",
    ],

    # Claim metadata ──────────────────────────────────────────────────────────
    "claimType": [
        r"Claim\s+Type\s*[:\-]\s*([^\n,]{3,60})",
        r"Type\s+of\s+Claim\s*[:\-]\s*([^\n,]{3,60})",
        r"Line\s+of\s+Business\s*[:\-]\s*([^\n,]{3,60})",
    ],
    "attachments": [
        r"Attachments?\s*[:\-]\s*([^\n]{3,200})",
        r"Supporting\s+Documents?\s*[:\-]\s*([^\n]{3,200})",
        r"Enclosures?\s*[:\-]\s*([^\n]{3,200})",
    ],
    "reportNumber": [
        r"Report\s+Number\s*[:\-]\s*([A-Z0-9][A-Z0-9\-]{2,19})\b",
        r"Police\s+Report\s*#?\s*[:\-]\s*([A-Z0-9][A-Z0-9\-]{2,19})\b",
        r"FIR\s+Number\s*[:\-]\s*([A-Z0-9][A-Z0-9\-]{2,19})\b",
    ],
    "carrierName": [
        r"Carrier\s*[:\-]\s*([A-Za-z][^\n]{3,60})",
        r"Insurance\s+Company\s*[:\-]\s*([A-Za-z][^\n]{3,60})",
    ],
    "naicCode": [
        r"NAIC\s*Code\s*[:\-]\s*(\d{4,6})\b",
        r"\bNAIC\s*[:\-]\s*(\d{4,6})\b",
    ],
}


def _parse_damage_amount(raw: str | None) -> float | None:
    if raw is None:
        return None
    try:
        return float(raw.replace(",", "").strip())
    except ValueError:
        return None


def extract_fields_from_text(text: str) -> dict[str, Any]:
    """Extract all FNOL fields from document text using regex."""
    fields: dict[str, Any] = {}

    for field_name, patterns in _PATTERNS.items():
        fields[field_name] = _first_match(text, patterns)

    # Clean multi-line description
    if fields.get("incidentDescription"):
        fields["incidentDescription"] = _clean(fields["incidentDescription"])

    # Numeric damage
    fields["estimatedDamageNumeric"] = _parse_damage_amount(fields.get("estimatedDamage"))

    # Injury detection
    injury_re = r"\b(injur|bodily|hospital|medical|whiplash|fracture|death|fatal)\b"
    fields["injuryDetected"] = bool(re.search(injury_re, text, re.IGNORECASE))
    if fields["injuryDetected"] and not fields.get("claimType"):
        fields["claimType"] = "injury (inferred)"

    # Fraud detection
    fraud_re = r"\b(fraud|fraudulent|staged|inconsistent|fabricat|suspicious)\b"
    fields["fraudKeywordsDetected"] = bool(re.search(fraud_re, text, re.IGNORECASE))

    return fields
