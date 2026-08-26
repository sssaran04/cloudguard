"""
checks/run_nginx_check.py
─────────────────────────────────────────────────────────────────────────────
Phase 3 — Runner Script for Nginx Error Log Check

Run this directly to execute the Nginx check and see its output:
    python checks/run_nginx_check.py
    python checks/run_nginx_check.py --threshold-critical 1   # low threshold for demo
"""

import sys
import os
import argparse

# ── Path setup ────────────────────────────────────────────────────────────────
_PROJECT_ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
if _PROJECT_ROOT not in sys.path:
    sys.path.insert(0, _PROJECT_ROOT)

if sys.platform == "win32":
    sys.stdout.reconfigure(encoding="utf-8", errors="replace")

from checks.nginx_check import (
    run_check,
    DEFAULT_NGINX_THRESHOLD_WARNING,
    DEFAULT_NGINX_THRESHOLD_CRITICAL,
)
from rca.nginx_rca import analyze
from checks.base import Status


def print_separator(char="─", width=60):
    print(char * width)


def print_result(check_result: dict, rca_result: dict):
    """Print a clean, readable version of the Nginx check + RCA results."""

    icons = {
        Status.OK:       "✓",
        Status.WARNING:  "⚠",
        Status.CRITICAL: "✗",
        Status.ERROR:    "✗",
    }
    colors = {
        Status.OK:       "\033[92m",
        Status.WARNING:  "\033[93m",
        Status.CRITICAL: "\033[91m",
        Status.ERROR:    "\033[91m",
    }
    reset = "\033[0m"

    status = check_result["status"]
    icon   = icons.get(status, "?")
    color  = colors.get(status, "")
    details = check_result.get("details", {})

    print()
    print_separator("═")
    print(f"  CLOUDGUARD — {check_result['check_name'].upper()}")
    print_separator("═")

    # ── Main metrics ──────────────────────────────────────────────────────────
    print(f"\nStatus:          {color}{icon} {status}{reset}")
    print(f"5xx Error Rate:  {color}{check_result['value']}%{reset}")
    print(f"Total Requests:  {details.get('total_requests', 0)}")
    print(f"Time Window:     Last {details.get('lookback_minutes', 5)} minutes")
    print(f"Timestamp:       {check_result['timestamp']}")
    print(f"GCP Metric:      {check_result['metric_type']}")

    # ── Diagnosis ─────────────────────────────────────────────────────────────
    print()
    print_separator()
    print("DIAGNOSIS")
    print_separator()
    print(check_result["diagnosis"])

    # ── Top error codes ───────────────────────────────────────────────────────
    top_errors = details.get("top_error_codes", [])
    if top_errors:
        print()
        print_separator()
        print("HTTP ERROR CODE BREAKDOWN (4xx & 5xx)")
        print_separator()
        print(f"  {'CODE':<10} {'COUNT':<10}")
        print(f"  {'─'*4}       {'─'*5}")
        for err in top_errors:
            # Highlight 5xx errors in red, 4xx in yellow
            err_color = "\033[91m" if err["code"] >= 500 else "\033[93m"
            print(f"  {err_color}{err['code']:<10}{reset} {err['count']:<10}")

    # ── Root Cause Analysis ───────────────────────────────────────────────────
    print()
    print_separator()
    print("ROOT CAUSE ANALYSIS")
    print_separator()
    print(f"Confidence: {rca_result['confidence']}")
    print()
    print("Root Cause:")
    print(f"  {rca_result['root_cause']}")

    if rca_result.get("action_steps"):
        print()
        print("Recommended Actions:")
        for step in rca_result["action_steps"]:
            print(f"  {step}")

    if rca_result.get("gcp_runbook_equivalent"):
        print()
        print("Real GCP Runbook Equivalent:")
        for line in rca_result["gcp_runbook_equivalent"].splitlines():
            print(f"  {line}")

    print()
    print_separator("═")
    print()


def main():
    parser = argparse.ArgumentParser(
        description="CloudGuard Phase 3 — Nginx Error Rate Check"
    )
    parser.add_argument(
        "--threshold-warning",
        type=float,
        default=DEFAULT_NGINX_THRESHOLD_WARNING,
        help=f"5xx error %% warning threshold (default: {DEFAULT_NGINX_THRESHOLD_WARNING})"
    )
    parser.add_argument(
        "--threshold-critical",
        type=float,
        default=DEFAULT_NGINX_THRESHOLD_CRITICAL,
        help=f"5xx error %% critical threshold (default: {DEFAULT_NGINX_THRESHOLD_CRITICAL})"
    )
    parser.add_argument(
        "--lookback",
        type=int,
        default=5,
        help="How many minutes of logs to analyze (default: 5)"
    )
    args = parser.parse_args()

    print(f"\nRunning Nginx check (looking back {args.lookback} minutes)...")
    print(f"Thresholds — WARNING: {args.threshold_warning}%  |  CRITICAL: {args.threshold_critical}%")

    check_result = run_check(
        warning_threshold=args.threshold_warning,
        critical_threshold=args.threshold_critical,
        lookback_minutes=args.lookback,
    )
    rca_result = analyze(check_result)
    print_result(check_result, rca_result)

    sys.exit(0 if check_result["passed"] else 1)


if __name__ == "__main__":
    main()
