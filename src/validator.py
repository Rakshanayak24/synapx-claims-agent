"""
Validate extracted FNOL fields.
Returns (missing_fields, validation_flags).
"""

from typing import Any

MANDATORY_FIELDS = [
    "policyNumber",
    "policyholderName",
    "incidentDate",
    "incidentLocation",
    "incidentDescription",
    "claimantName",
    "assetType",
    "estimatedDamage",
    "claimType",
]


def validate_fields(
    extracted: dict[str, Any], raw_text: str = ""
) -> tuple[list[str], list[str]]:
    """
    Check for missing mandatory fields and flag inconsistencies.

    Returns:
        missing  – list of field names that are absent or None
        flags    – list of human-readable validation warnings
    """
    missing: list[str] = []
    flags: list[str] = []

    # ── Missing mandatory fields ───────────────────────────────────────────
    for field in MANDATORY_FIELDS:
        value = extracted.get(field)
        if value is None or (isinstance(value, str) and value.strip() == ""):
            missing.append(field)

    # ── Damage amount sanity ───────────────────────────────────────────────
    numeric = extracted.get("estimatedDamageNumeric")
    if numeric is not None:
        if numeric < 0:
            flags.append("Negative damage estimate – likely data error.")
        if numeric > 10_000_000:
            flags.append(
                f"Unusually high damage estimate ({numeric:,.0f}) – manual review recommended."
            )

    # ── Fraud keyword detection ────────────────────────────────────────────
    if extracted.get("fraudKeywordsDetected"):
        flags.append(
            "Fraud-indicative keywords detected in document text."
        )

    # ── Injury marker ─────────────────────────────────────────────────────
    if extracted.get("injuryDetected"):
        flags.append("Injury-related language detected – specialist review may be required.")

    # ── VIN format check ──────────────────────────────────────────────────
    vin = extracted.get("assetId")
    if vin and len(vin) == 17:
        # Basic VIN check: no I, O, Q allowed
        import re
        if re.search(r"[IOQ]", vin):
            flags.append(f"VIN '{vin}' contains invalid characters (I, O, or Q).")

    # ── Date presence without time ────────────────────────────────────────
    if extracted.get("incidentDate") and not extracted.get("incidentTime"):
        flags.append("Incident time not recorded – consider requesting from insured.")

    return missing, flags
