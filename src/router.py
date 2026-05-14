"""
Claim routing engine.
Applies priority-ordered rules and returns (route, reasoning).
"""

from typing import Any

# Route labels
ROUTE_FAST_TRACK     = "Fast-track"
ROUTE_MANUAL_REVIEW  = "Manual Review"
ROUTE_INVESTIGATION  = "Investigation Flag"
ROUTE_SPECIALIST     = "Specialist Queue"

FAST_TRACK_THRESHOLD = 25_000  # currency units


def route_claim(
    extracted: dict[str, Any],
    missing: list[str],
    flags: list[str],
) -> tuple[str, str]:
    """
    Apply routing rules in priority order.

    Priority:
      1. Fraud keywords          → Investigation Flag  (highest priority)
      2. Injury claim type       → Specialist Queue
      3. Missing mandatory field → Manual Review
      4. Damage < 25,000         → Fast-track
      5. Damage ≥ 25,000         → Manual Review (large loss)
      6. Default                 → Manual Review

    Returns:
        (route_label, plain-English reasoning)
    """
    reasons: list[str] = []

    # ── Rule 1: Fraud keywords ────────────────────────────────────────────
    if extracted.get("fraudKeywordsDetected"):
        return (
            ROUTE_INVESTIGATION,
            "Fraud-indicative language was detected in the document. "
            "Claim escalated to the Investigation team for deeper scrutiny before any payout.",
        )

    # ── Rule 2: Injury claim ──────────────────────────────────────────────
    claim_type_raw = (extracted.get("claimType") or "").lower()
    injury_inferred = extracted.get("injuryDetected", False)
    if "injury" in claim_type_raw or injury_inferred:
        return (
            ROUTE_SPECIALIST,
            "Claim type is identified as involving bodily injury (either explicitly stated "
            "or inferred from injury-related language). Routed to the Specialist Queue for "
            "medical liability assessment.",
        )

    # ── Rule 3: Missing mandatory fields ─────────────────────────────────
    if missing:
        return (
            ROUTE_MANUAL_REVIEW,
            f"The following mandatory fields are absent: {', '.join(missing)}. "
            "The claim cannot be auto-processed until these are supplied. "
            "Routed to Manual Review for follow-up with the insured.",
        )

    # ── Rule 4 & 5: Damage threshold ─────────────────────────────────────
    numeric = extracted.get("estimatedDamageNumeric")
    if numeric is not None:
        if numeric < FAST_TRACK_THRESHOLD:
            return (
                ROUTE_FAST_TRACK,
                f"All mandatory fields are present and the estimated damage "
                f"({numeric:,.2f}) is below the ₹25,000 fast-track threshold. "
                "Claim qualifies for automated fast-track processing.",
            )
        else:
            return (
                ROUTE_MANUAL_REVIEW,
                f"Estimated damage ({numeric:,.2f}) meets or exceeds the ₹25,000 threshold. "
                "High-value claims require manual adjuster review before approval.",
            )

    # ── Default ───────────────────────────────────────────────────────────
    return (
        ROUTE_MANUAL_REVIEW,
        "Unable to determine estimated damage amount. Defaulting to Manual Review "
        "to ensure complete adjuster assessment.",
    )
