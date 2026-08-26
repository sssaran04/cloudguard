"""
checks/run_ssh_check.py
─────────────────────────────────────────────────────────────────────────────
Phase 4 — Runner Script for SSH Auth Failures Check

Run this directly to execute the SSH check and see its output:
    python checks/run_ssh_check.py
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

from checks.ssh_auth_check import (
    run_check,
    DEFAULT_SSH_WARNING,
    DEFAULT_SSH_CRITICAL,
)
from rca.ssh_auth_rca import analyze
from checks.base import Status


def print_separator(char="─", width=60):
    print(char * width)


def print_result(check_result: dict, rca_result: dict):
    """Print a clean, readable version of the SSH check + RCA results."""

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
    print(f"Total Failures:  {color}{check_result['value']}{reset}")
    print(f"Time Window:     Last {details.get('lookback_minutes', 15)} minutes")
    print(f"Timestamp:       {check_result['timestamp']}")
    print(f"GCP Metric:      {check_result['metric_type']}")

    # ── Diagnosis ─────────────────────────────────────────────────────────────
    print()
    print_separator()
    print("DIAGNOSIS")
    print_separator()
    print(check_result["diagnosis"])

    # ── Top Attacking IPs ─────────────────────────────────────────────────────
    top_ips = details.get("top_ips", [])
    if top_ips:
        print()
        print_separator()
        print("TOP ATTACKING IPs")
        print_separator()
        print(f"  {'IP ADDRESS':<16} {'FAILURES':<10}")
        print(f"  {'─'*10}       {'─'*8}")
        for item in top_ips:
            print(f"  {item['ip']:<16} {item['count']:<10}")

    # ── Top Targeted Users ────────────────────────────────────────────────────
    top_users = details.get("top_users", [])
    if top_users:
        print()
        print_separator()
        print("TOP TARGETED USERNAMES")
        print_separator()
        print(f"  {'USERNAME':<16} {'ATTEMPTS':<10}")
        print(f"  {'─'*8}         {'─'*8}")
        for item in top_users:
            print(f"  {item['user']:<16} {item['count']:<10}")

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
        description="CloudGuard Phase 4 — SSH Auth Failures Check"
    )
    parser.add_argument(
        "--threshold-warning",
        type=int,
        default=DEFAULT_SSH_WARNING,
        help=f"Warning threshold (default: {DEFAULT_SSH_WARNING})"
    )
    parser.add_argument(
        "--threshold-critical",
        type=int,
        default=DEFAULT_SSH_CRITICAL,
        help=f"Critical threshold (default: {DEFAULT_SSH_CRITICAL})"
    )
    parser.add_argument(
        "--lookback",
        type=int,
        default=15,
        help="How many minutes of logs to analyze (default: 15)"
    )
    args = parser.parse_args()

    print(f"\nRunning SSH Auth check (looking back {args.lookback} minutes)...")
    print(f"Thresholds — WARNING: {args.threshold_warning}  |  CRITICAL: {args.threshold_critical}")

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
