"""
Pydantic schemas for FNOL extraction output.
Ensures strict, typed, validated output at every stage of the pipeline.
"""

from __future__ import annotations
from typing import Optional, Literal
from pydantic import BaseModel, Field, field_validator, model_validator


# ── Sub-models ────────────────────────────────────────────────────────────────

class PolicyInfo(BaseModel):
    policyNumber: Optional[str] = None
    policyholderName: Optional[str] = None
    effectiveDateStart: Optional[str] = None
    effectiveDateEnd: Optional[str] = None
    carrierName: Optional[str] = None
    naicCode: Optional[str] = None


class IncidentInfo(BaseModel):
    incidentDate: Optional[str] = None
    incidentTime: Optional[str] = None
    incidentLocation: Optional[str] = None
    incidentDescription: Optional[str] = None


class InvolvedParties(BaseModel):
    claimantName: Optional[str] = None
    thirdPartyNames: Optional[str] = None
    contactPhone: Optional[str] = None
    contactEmail: Optional[str] = None


class AssetDetails(BaseModel):
    assetType: Optional[str] = None
    assetId: Optional[str] = None       # VIN or plate
    assetMake: Optional[str] = None
    assetModel: Optional[str] = None
    assetYear: Optional[str] = None
    estimatedDamage: Optional[str] = None
    estimatedDamageNumeric: Optional[float] = None


class ClaimMetadata(BaseModel):
    claimType: Optional[str] = None
    attachments: Optional[str] = None
    reportNumber: Optional[str] = None


class DerivedSignals(BaseModel):
    injuryDetected: bool = False
    fraudKeywordsDetected: bool = False
    extractionMethod: str = "regex"          # "regex" | "llm" | "hybrid"
    llmConfidence: Optional[float] = None    # 0–1, set when LLM is used


# ── Flat extracted fields (for backward compat + JSON output) ─────────────────

class ExtractedFields(BaseModel):
    # Policy
    policyNumber: Optional[str] = None
    policyholderName: Optional[str] = None
    effectiveDateStart: Optional[str] = None
    effectiveDateEnd: Optional[str] = None
    carrierName: Optional[str] = None
    naicCode: Optional[str] = None
    # Incident
    incidentDate: Optional[str] = None
    incidentTime: Optional[str] = None
    incidentLocation: Optional[str] = None
    incidentDescription: Optional[str] = None
    # Parties
    claimantName: Optional[str] = None
    thirdPartyNames: Optional[str] = None
    contactPhone: Optional[str] = None
    contactEmail: Optional[str] = None
    # Asset
    assetType: Optional[str] = None
    assetId: Optional[str] = None
    assetMake: Optional[str] = None
    assetModel: Optional[str] = None
    assetYear: Optional[str] = None
    estimatedDamage: Optional[str] = None
    estimatedDamageNumeric: Optional[float] = None
    # Metadata
    claimType: Optional[str] = None
    attachments: Optional[str] = None
    reportNumber: Optional[str] = None
    # Derived
    injuryDetected: bool = False
    fraudKeywordsDetected: bool = False
    extractionMethod: str = "regex"
    llmConfidence: Optional[float] = None

    @field_validator("estimatedDamageNumeric", mode="before")
    @classmethod
    def parse_damage(cls, v):
        if isinstance(v, str):
            try:
                return float(v.replace(",", "").strip())
            except ValueError:
                return None
        return v

    def to_flat_dict(self) -> dict:
        return self.model_dump()


# ── Final output schema ───────────────────────────────────────────────────────

RouteLabel = Literal[
    "Fast-track",
    "Manual Review",
    "Investigation Flag",
    "Specialist Queue",
]


class ClaimResult(BaseModel):
    """The canonical output schema required by the assessment brief."""

    extractedFields: ExtractedFields
    missingFields: list[str] = Field(default_factory=list)
    validationFlags: list[str] = Field(default_factory=list)
    recommendedRoute: RouteLabel
    reasoning: str

    def to_output_dict(self) -> dict:
        """Serialise to the exact JSON shape specified in the brief."""
        d = self.model_dump()
        # Flatten extractedFields to plain dict
        d["extractedFields"] = self.extractedFields.to_flat_dict()
        return d
