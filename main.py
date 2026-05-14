#!/usr/bin/env python3
"""
Synapx Claims Processing Agent — CLI

Usage:
    python main.py --demo                    # run all 5 sample claims
    python main.py <file.txt>               # process a single TXT FNOL
    python main.py <file.pdf>               # process a PDF FNOL
    python main.py <file.txt> --no-llm     # regex-only (no API key needed)
    python main.py --demo --no-llm         # demo without API calls
"""

from __future__ import annotations

import sys
import json
import os
import time
import logging
import argparse
from pathlib import Path

# ── colour helpers ────────────────────────────────────────────────────────────
RESET  = "\033[0m"
BOLD   = "\033[1m"
DIM    = "\033[2m"
GREEN  = "\033[32m"
YELLOW = "\033[33m"
RED    = "\033[31m"
CYAN   = "\033[36m"
PURPLE = "\033[35m"
BLUE   = "\033[34m"

ROUTE_COLOURS = {
    "Fast-track":         GREEN,
    "Manual Review":      YELLOW,
    "Investigation Flag": RED,
    "Specialist Queue":   PURPLE,
}
ROUTE_ICONS = {
    "Fast-track":         "✓",
    "Manual Review":      "⚠",
    "Investigation Flag": "⚑",
    "Specialist Queue":   "✚",
}


def _colour(text: str, colour: str) -> str:
    if sys.stdout.isatty():
        return f"{colour}{text}{RESET}"
    return text


def _banner() -> None:
    print(_colour("""
╔══════════════════════════════════════════════════════════════╗
║          SYNAPX  ·  Claims Intelligence Agent  v2.0         ║
║     Hybrid Regex + LLM  ·  Pydantic Validated  ·  Fast      ║
╚══════════════════════════════════════════════════════════════╝""", CYAN))


def _print_result(result: dict, elapsed_ms: float, idx: int | None = None) -> None:
    route = result["recommendedRoute"]
    colour = ROUTE_COLOURS.get(route, RESET)
    icon   = ROUTE_ICONS.get(route, "·")
    method = result["extractedFields"].get("extractionMethod", "regex")
    conf   = result["extractedFields"].get("llmConfidence")

    prefix = f"[{idx}] " if idx is not None else ""
    print()
    print(_colour(f"  {prefix}{icon}  {route}", colour + BOLD))
    print(_colour(f"     {result['reasoning']}", DIM))
    print()

    # Extraction method badge
    method_label = {
        "regex":  _colour("  REGEX-ONLY  ", BLUE),
        "llm":    _colour("  LLM         ", PURPLE),
        "hybrid": _colour("  HYBRID ✦    ", CYAN),
    }.get(method, method)
    conf_str = f"  confidence {conf:.0%}" if conf is not None else ""
    print(f"  Extraction: {method_label}{conf_str}")
    print()

    # Key fields table
    ef = result["extractedFields"]
    rows = [
        ("Policy #",      ef.get("policyNumber")),
        ("Policyholder",  ef.get("policyholderName")),
        ("Date of Loss",  ef.get("incidentDate")),
        ("Location",      ef.get("incidentLocation")),
        ("Claim Type",    ef.get("claimType")),
        ("Asset",         " ".join(filter(None, [ef.get("assetYear"), ef.get("assetMake"), ef.get("assetModel")])) or None),
        ("Damage Est.",   f"₹ {ef.get('estimatedDamage')}" if ef.get("estimatedDamage") else None),
        ("Claimant",      ef.get("claimantName")),
        ("Attachments",   ef.get("attachments")),
    ]
    for label, val in rows:
        val_str = _colour(str(val), RESET) if val else _colour("—", DIM)
        print(f"  {label:<14}  {val_str}")

    # Missing fields
    if result["missingFields"]:
        tags = "  ".join(_colour(f"[{f}]", RED) for f in result["missingFields"])
        print(f"\n  {_colour('Missing:', RED + BOLD)}  {tags}")

    # Validation flags
    for flag in result.get("validationFlags", []):
        print(f"  {_colour('⚑', YELLOW)}  {_colour(flag, YELLOW)}")

    print(_colour(f"\n  Processed in {elapsed_ms:.0f} ms", DIM))
    print(_colour("  " + "─" * 60, DIM))


# ── Sample documents ──────────────────────────────────────────────────────────
SAMPLES = [
    {
        "name": "Fast-track Auto Claim",
        "text": open("sample_fnols/claim_fast_track.txt").read(),
    },
    {
        "name": "Bodily Injury Claim → Specialist Queue",
        "text": open("sample_fnols/claim_injury.txt").read(),
    },
    {
        "name": "Fraud Flag → Investigation",
        "text": open("sample_fnols/claim_fraud_flag.txt").read(),
    },
    {
        "name": "Incomplete Submission → Manual Review",
        "text": open("sample_fnols/claim_missing_fields.txt").read(),
    },
    {
        "name": "High-Value Collision → Manual Review",
        "text": open("sample_fnols/claim_high_value.txt").read(),
    },
]


def run_demo(use_llm: bool) -> None:
    from src.agent import process_fnol_text

    _banner()
    llm_note = (
        _colour("  LLM gap-fill ENABLED  (set ANTHROPIC_API_KEY)", GREEN)
        if (use_llm and os.getenv("ANTHROPIC_API_KEY"))
        else _colour("  LLM gap-fill DISABLED  (pass --no-llm or set ANTHROPIC_API_KEY)", YELLOW)
    )
    print(llm_note)
    print()

    totals = {"Fast-track": 0, "Manual Review": 0, "Investigation Flag": 0, "Specialist Queue": 0}

    for i, doc in enumerate(SAMPLES, 1):
        print(_colour(f"  ── [{i}/{len(SAMPLES)}] {doc['name']}", BOLD))
        t0 = time.perf_counter()
        result = process_fnol_text(doc["text"], use_llm=use_llm)
        elapsed = (time.perf_counter() - t0) * 1000
        _print_result(result, elapsed, idx=i)
        totals[result["recommendedRoute"]] = totals.get(result["recommendedRoute"], 0) + 1

    print()
    print(_colour("  ══ Session Summary ══════════════════════════════════", CYAN))
    for route, count in totals.items():
        if count:
            c = ROUTE_COLOURS.get(route, "")
            icon = ROUTE_ICONS.get(route, "·")
            print(f"  {_colour(icon + ' ' + route, c):<30}  {count} claim(s)")
    print()


def run_file(path: str, use_llm: bool, as_json: bool) -> None:
    from src.agent import process_fnol

    _banner()
    t0 = time.perf_counter()
    result = process_fnol(path, use_llm=use_llm)
    elapsed = (time.perf_counter() - t0) * 1000

    if as_json:
        print(json.dumps(result, indent=2, ensure_ascii=False))
    else:
        _print_result(result, elapsed)


def main() -> None:
    parser = argparse.ArgumentParser(
        description="Synapx Claims Processing Agent",
        formatter_class=argparse.RawDescriptionHelpFormatter,
        epilog=__doc__,
    )
    parser.add_argument("file", nargs="?", help="Path to FNOL file (PDF or TXT)")
    parser.add_argument("--demo",   action="store_true", help="Run all 5 sample claims")
    parser.add_argument("--no-llm", action="store_true", help="Disable LLM, use regex only")
    parser.add_argument("--json",   action="store_true", help="Output raw JSON")
    args = parser.parse_args()

    use_llm = not args.no_llm

    if args.demo:
        run_demo(use_llm=use_llm)
    elif args.file:
        run_file(args.file, use_llm=use_llm, as_json=args.json)
    else:
        parser.print_help()


if __name__ == "__main__":
    main()
