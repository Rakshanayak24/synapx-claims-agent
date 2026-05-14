"""
Unit tests for the Synapx Claims Processing Agent.
Run: pytest tests/test_agent.py -v
"""

import pytest
from src.extractor import extract_fields_from_text
from src.validator import validate_fields, MANDATORY_FIELDS
from src.router import (
    route_claim,
    ROUTE_FAST_TRACK,
    ROUTE_MANUAL_REVIEW,
    ROUTE_INVESTIGATION,
    ROUTE_SPECIALIST,
)
from src.agent import process_fnol_text


# ── Fixtures ──────────────────────────────────────────────────────────────────

FAST_TRACK_TEXT = """
Policy Number: AUTO-2024-001
Policyholder Name: Test User
Date of Loss: 01/01/2024
Time: 10:00 AM
Location of Loss: Main Street, Mumbai
Description of Accident: Minor fender-bender in parking lot. No injuries.
Claimant: Test User
Asset Type: Sedan
Line of Business: Private Passenger Auto
Claim Type: Own Damage
Estimate Amount: 12000
VIN: 1HGBH41JXMN109186
Plate Number: MH01AB1234
Make: Honda
Model: City
Year: 2020
"""

INJURY_TEXT = """
Policy Number: POL-2024-002
Policyholder Name: Jane Doe
Date of Loss: 15/02/2024
Time: 08:30 AM
Location of Loss: Highway 1, Pune
Description of Accident: Vehicle collision resulting in injuries. Claimant
was hospitalized with whiplash and fractures.
Claimant: Jane Doe
Asset Type: SUV
Claim Type: Bodily Injury
Estimate Amount: 95000
"""

FRAUD_TEXT = """
Policy Number: COM-2024-999
Policyholder Name: Suspicious Corp
Date of Loss: 20/03/2024
Location of Loss: Abandoned area
Description of Accident: The claim appears staged and inconsistent with
witness reports. Possible fraudulent activity detected.
Claimant: Suspicious Corp
Asset Type: Truck
Claim Type: Theft
Estimate Amount: 500000
"""

MISSING_FIELDS_TEXT = """
Date of Loss: 10/04/2024
Location of Loss: Expressway
Description of Accident: Skidded off road during rain.
Asset Type: Sedan
Claim Type: Own Damage
Estimate Amount: 72000
"""

# ── Extractor tests ───────────────────────────────────────────────────────────

class TestExtractor:
    def test_policy_number_extracted(self):
        fields = extract_fields_from_text(FAST_TRACK_TEXT)
        assert fields["policyNumber"] == "AUTO-2024-001"

    def test_policyholder_name(self):
        fields = extract_fields_from_text(FAST_TRACK_TEXT)
        assert "Test User" in (fields["policyholderName"] or "")

    def test_incident_date(self):
        fields = extract_fields_from_text(FAST_TRACK_TEXT)
        assert "01/01/2024" in (fields["incidentDate"] or "")

    def test_estimate_numeric(self):
        fields = extract_fields_from_text(FAST_TRACK_TEXT)
        assert fields["estimatedDamageNumeric"] == 12000.0

    def test_injury_detected(self):
        fields = extract_fields_from_text(INJURY_TEXT)
        assert fields["injuryDetected"] is True

    def test_no_injury_detected(self):
        fields = extract_fields_from_text(FAST_TRACK_TEXT)
        assert fields["injuryDetected"] is False

    def test_fraud_keywords_detected(self):
        fields = extract_fields_from_text(FRAUD_TEXT)
        assert fields["fraudKeywordsDetected"] is True

    def test_no_fraud_keywords(self):
        fields = extract_fields_from_text(FAST_TRACK_TEXT)
        assert fields["fraudKeywordsDetected"] is False

    def test_vin_extraction(self):
        fields = extract_fields_from_text(FAST_TRACK_TEXT)
        assert fields["assetId"] == "1HGBH41JXMN109186"

    def test_claim_type_extraction(self):
        fields = extract_fields_from_text(FAST_TRACK_TEXT)
        assert fields["claimType"] is not None


# ── Validator tests ───────────────────────────────────────────────────────────

class TestValidator:
    def test_no_missing_for_complete_claim(self):
        fields = extract_fields_from_text(FAST_TRACK_TEXT)
        missing, _ = validate_fields(fields, FAST_TRACK_TEXT)
        assert len(missing) == 0

    def test_missing_for_incomplete_claim(self):
        fields = extract_fields_from_text(MISSING_FIELDS_TEXT)
        missing, _ = validate_fields(fields, MISSING_FIELDS_TEXT)
        assert "policyNumber" in missing
        assert "policyholderName" in missing

    def test_fraud_flag_raised(self):
        fields = extract_fields_from_text(FRAUD_TEXT)
        _, flags = validate_fields(fields, FRAUD_TEXT)
        assert any("fraud" in f.lower() or "Fraud" in f for f in flags)

    def test_injury_flag_raised(self):
        fields = extract_fields_from_text(INJURY_TEXT)
        _, flags = validate_fields(fields, INJURY_TEXT)
        assert any("injury" in f.lower() or "Injury" in f for f in flags)


# ── Router tests ──────────────────────────────────────────────────────────────

class TestRouter:
    def test_fast_track_route(self):
        fields = extract_fields_from_text(FAST_TRACK_TEXT)
        missing, flags = validate_fields(fields, FAST_TRACK_TEXT)
        route, _ = route_claim(fields, missing, flags)
        assert route == ROUTE_FAST_TRACK

    def test_investigation_route(self):
        fields = extract_fields_from_text(FRAUD_TEXT)
        missing, flags = validate_fields(fields, FRAUD_TEXT)
        route, _ = route_claim(fields, missing, flags)
        assert route == ROUTE_INVESTIGATION

    def test_specialist_route(self):
        fields = extract_fields_from_text(INJURY_TEXT)
        missing, flags = validate_fields(fields, INJURY_TEXT)
        route, _ = route_claim(fields, missing, flags)
        assert route == ROUTE_SPECIALIST

    def test_manual_review_missing_fields(self):
        fields = extract_fields_from_text(MISSING_FIELDS_TEXT)
        missing, flags = validate_fields(fields, MISSING_FIELDS_TEXT)
        route, _ = route_claim(fields, missing, flags)
        assert route == ROUTE_MANUAL_REVIEW


# ── Integration / pipeline tests ──────────────────────────────────────────────

class TestPipeline:
    def test_output_schema(self):
        result = process_fnol_text(FAST_TRACK_TEXT)
        assert "extractedFields" in result
        assert "missingFields" in result
        assert "recommendedRoute" in result
        assert "reasoning" in result
        assert isinstance(result["missingFields"], list)
        assert isinstance(result["reasoning"], str)

    def test_fraud_priority_over_injury(self):
        # If both fraud keywords and injury present, fraud wins
        combined = FRAUD_TEXT + "\nClaimant sustained fractures and was hospitalized."
        result = process_fnol_text(combined)
        assert result["recommendedRoute"] == ROUTE_INVESTIGATION

    def test_reasoning_non_empty(self):
        result = process_fnol_text(FAST_TRACK_TEXT)
        assert len(result["reasoning"]) > 10

    def test_high_value_manual_review(self):
        text = FAST_TRACK_TEXT.replace("Estimate Amount: 12000", "Estimate Amount: 500000")
        result = process_fnol_text(text)
        assert result["recommendedRoute"] == ROUTE_MANUAL_REVIEW
