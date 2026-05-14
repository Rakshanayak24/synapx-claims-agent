# 🛡️ Synapx – Autonomous Insurance Claims Processing Agent

A production-grade FNOL (First Notice of Loss) processing agent that uses a **hybrid Regex + LLM pipeline** to extract structured data from insurance claim documents, validate mandatory fields, detect fraud signals, classify claims, and route them to the correct workflow — all with typed Pydantic output and a plain-English reasoning explanation.

---

## 📋 Table of Contents

- [Architecture](#architecture)
- [Fields Extracted](#fields-extracted)
- [Routing Rules](#routing-rules)
- [Output Format](#output-format)
- [Setup](#setup)
- [Usage](#usage)
- [Running Tests](#running-tests)
- [Sample Results](#sample-results)
- [Design Decisions](#design-decisions)

---

## Architecture

```
Input (PDF / TXT / raw text)
        │
        ▼
  pdf_reader.py        ← PyMuPDF or pdfplumber
        │
        ▼
  extractor.py         ← Regex pass (fast, deterministic, traceable)
        │
        ▼
  llm_extractor.py     ← Claude API gap-fill for fields regex missed
        │                  (skipped if ANTHROPIC_API_KEY not set)
        ▼
  models.py            ← Pydantic ExtractedFields validation
        │
        ▼
  validator.py         ← Mandatory field check + anomaly flags
        │
        ▼
  router.py            ← Priority-ordered rule engine
        │
        ▼
  models.py            ← Pydantic ClaimResult → JSON output
```

### Hybrid Extraction Strategy

| Mode | When | `extractionMethod` |
|---|---|---|
| **Regex-only** | All mandatory fields found by regex, or no API key | `"regex"` |
| **Hybrid** | Regex misses ≥1 mandatory field; LLM fills gaps | `"hybrid"` |
| **LLM-only** | (future) full LLM pass for scanned/handwritten docs | `"llm"` |

This means:
- **Fast + free** for well-structured ACORD forms (regex handles them in < 10 ms)
- **Accurate** for messy free-text FNOLs (Claude fills what regex misses)
- **Traceable** — every extraction is tagged with its source method

---

## Project Structure

```
synapx-claims-agent/
├── main.py                    # CLI (--demo, --no-llm, --json flags)
├── src/
│   ├── agent.py               # Orchestration pipeline
│   ├── extractor.py           # Regex extraction (20+ fields, label-bleed-free)
│   ├── llm_extractor.py       # Claude API gap-fill
│   ├── validator.py           # Mandatory field checks + anomaly flags
│   ├── router.py              # Priority-ordered routing engine
│   ├── models.py              # Pydantic schemas (ExtractedFields, ClaimResult)
│   └── pdf_reader.py          # PDF text extraction
├── sample_fnols/              # 5 realistic FNOL documents
├── tests/test_agent.py        # 22 unit + integration tests
├── demo_ui.html               # Standalone browser demo dashboard
├── requirements.txt
└── README.md
```

---

## Fields Extracted

| Category | Fields |
|---|---|
| **Policy** | `policyNumber`, `policyholderName`, `effectiveDateStart`, `effectiveDateEnd`, `carrierName`, `naicCode` |
| **Incident** | `incidentDate`, `incidentTime`, `incidentLocation`, `incidentDescription` |
| **Parties** | `claimantName`, `thirdPartyNames`, `contactPhone`, `contactEmail` |
| **Asset** | `assetType`, `assetId` (VIN/plate), `assetMake`, `assetModel`, `assetYear`, `estimatedDamage` |
| **Metadata** | `claimType`, `attachments`, `reportNumber` |
| **Derived** | `estimatedDamageNumeric`, `injuryDetected`, `fraudKeywordsDetected`, `extractionMethod`, `llmConfidence` |

---

## Routing Rules

Rules are evaluated in strict priority order:

| Priority | Condition | Route |
|:---:|---|---|
| 1 | Fraud keywords detected (`fraud`, `staged`, `inconsistent`, `fabricat`, `suspicious`) | `Investigation Flag` |
| 2 | Injury claim type or injury keywords (`injur`, `hospital`, `whiplash`, `fracture`, `fatal`) | `Specialist Queue` |
| 3 | Any mandatory field is missing | `Manual Review` |
| 4 | Estimated damage < 25,000 | `Fast-track` |
| 5 | Estimated damage ≥ 25,000 | `Manual Review` |
| 6 | Damage amount undetermined | `Manual Review` |

---

## Output Format

```json
{
  "extractedFields": {
    "policyNumber": "AUTO-2024-88231",
    "policyholderName": "Rajesh Kumar Sharma",
    "incidentDate": "14/03/2024",
    "incidentTime": "09:30 AM",
    "incidentLocation": "Outer Ring Road, near Marathahalli, Bengaluru",
    "incidentDescription": "Insured vehicle was rear-ended at a traffic signal by an unknown vehicle. Minor rear bumper damage. No injuries.",
    "claimantName": "Rajesh Kumar Sharma",
    "assetType": "Private Passenger Auto",
    "assetId": "MA3FJEB1S00123456",
    "assetMake": "Maruti Suzuki",
    "assetModel": "Swift Dzire",
    "assetYear": "2020",
    "estimatedDamage": "18500",
    "estimatedDamageNumeric": 18500.0,
    "claimType": "Own Damage",
    "injuryDetected": false,
    "fraudKeywordsDetected": false,
    "extractionMethod": "hybrid",
    "llmConfidence": 0.95
  },
  "missingFields": [],
  "validationFlags": [],
  "recommendedRoute": "Fast-track",
  "reasoning": "All mandatory fields are present and the estimated damage (18,500.00) is below the 25,000 fast-track threshold. Claim qualifies for automated fast-track processing."
}
```

---

## Setup

```bash
# Clone / unzip the project
cd synapx-claims-agent

# Install dependencies
pip install -r requirements.txt

# Optional: set Anthropic API key for LLM hybrid mode
export ANTHROPIC_API_KEY=sk-ant-...
```

Without `ANTHROPIC_API_KEY`, the agent runs in regex-only mode automatically. No error, no crash — it just skips the LLM step.

---

## Usage

### Rich CLI demo (5 sample claims)

```bash
python main.py --demo
```

### Process a single file

```bash
python main.py sample_fnols/claim_fast_track.txt
python main.py sample_fnols/claim_injury.txt
python main.py sample_fnols/claim_fraud_flag.txt
python main.py path/to/your/claim.pdf
```

### Output raw JSON

```bash
python main.py sample_fnols/claim_high_value.txt --json
```

### Regex-only mode (no API calls)

```bash
python main.py --demo --no-llm
```

### Python library

```python
from src.agent import process_fnol, process_fnol_text
import json

# From file
result = process_fnol("sample_fnols/claim_fast_track.txt")
print(result["recommendedRoute"])   # "Fast-track"

# From raw text (LLM enabled by default if ANTHROPIC_API_KEY is set)
result = process_fnol_text(raw_text, use_llm=True)
print(json.dumps(result, indent=2))
```

### Browser demo

Open `demo_ui.html` in any browser — no server needed. Load any of the 5 samples with one click, see live extraction + routing + raw JSON.

---

## Running Tests

```bash
pytest tests/test_agent.py -v
```

**22/22 tests pass**, covering:
- Regex extraction accuracy (policy numbers, VINs, dates, amounts, signals)
- Validator: missing field detection, fraud/injury flag generation  
- Router: all 4 route types, priority ordering, high-value threshold
- Pipeline: schema compliance, fraud-over-injury priority, end-to-end correctness

---

## Sample Results

| Sample | Route | Key Reason |
|---|---|---|
| `claim_fast_track.txt` | ✅ Fast-track | All fields present, damage < threshold |
| `claim_injury.txt` | 🏥 Specialist Queue | Bodily injury + hospitalization keywords |
| `claim_fraud_flag.txt` | 🔍 Investigation Flag | "staged", "inconsistent", "fraudulent" found |
| `claim_missing_fields.txt` | 📋 Manual Review | Policy number, policyholder, claimant missing |
| `claim_high_value.txt` | 📋 Manual Review | All fields complete but damage ≥ threshold |

---

## Design Decisions

### Why hybrid Regex + LLM, not just LLM?

| Concern | Regex | LLM |
|---|---|---|
| Speed | < 10 ms | ~1–2 s per call |
| Cost | Free | Per-token |
| Determinism | ✓ Always same output | Probabilistic |
| Auditability | Every value traced to a pattern | Opaque |
| Messy free-text | ✗ May miss | ✓ Handles naturally |

The hybrid gives you the best of both: regex for the 80% of structured ACORD forms, LLM for the 20% where fields are in free prose or non-standard positions. The `extractionMethod` field in the output makes the tradeoff fully transparent.

### Why Pydantic?

Schema validation is non-negotiable in insurance. Pydantic ensures:
- Every output field has a declared type
- Invalid data (e.g. negative damage) is caught at model construction
- The output JSON is always schema-compliant, making downstream integration trivial

### Why priority-ordered rules for routing?

Insurance SLAs require unambiguous, auditable routing decisions. A rule engine maps every decision to exactly one named rule, logged in the `reasoning` field — essential for claims audit trails.

---

## Author

Built for the Synapx Assessment — Autonomous Insurance Claims Processing Agent.
