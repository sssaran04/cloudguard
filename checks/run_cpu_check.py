"""
checks/run_cpu_check.py
─────────────────────────────────────────────────────────────────────────────
Phase 1 — Runner Script for High CPU Detection

Run this directly to execute the CPU check and see its output:
    python checks/run_cpu_check.py
    python checks/run_cpu_check.py --threshold-critical 50   # lower threshold for demo

This is separate from cloudguard.py (the main engine) so you can run
individual checks in isolation during development and demos.
"""

import sys
import os
import argparse

# Make sure we can import from the project root
sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
# Fix Windows terminal encoding
if sys.platform == "win32":
    sys.stdout.reconfigure(encoding="utf-8", errors="replace")

from checks.cpu_check import run_check, DEFAULT_CPU_THRESHOLD_WARNING, DEFAULT_CPU_THRESHOLD_CRITICAL
from rca.cpu_rca import analyze
from checks.base import Status


def print_separator(char="─", width=60):
    print(char * width)


def print_result(check_result: dict, rca_result: dict):
    """Print a clean, readable version of the check + RCA results."""

    # ── Status icon ───────────────────────────────────────────────────────────
    icons = {
        Status.OK:       "✓",
        Status.WARNING:  "⚠",
        Status.CRITICAL: "✗",
        Status.ERROR:    "✗",
        Status.UNKNOWN:  "?",
    }
    colors_ansi = {
        Status.OK:       "\033[92m",   # Green
        Status.WARNING:  "\033[93m",   # Yellow
        Status.CRITICAL: "\033[91m",   # Red
        Status.ERROR:    "\033[91m",   # Red
        Status.UNKNOWN:  "\033[90m",   # Grey
    }
    reset = "\033[0m"

    status = check_result["status"]
    icon   = icons.get(status, "?")
    color  = colors_ansi.get(status, "")

    print()
    print_separator("═")
    print(f"  CLOUDGUARD — {check_result['check_name'].upper()}")
    print_separator("═")

    # ── Main result ───────────────────────────────────────────────────────────
    print(f"\nStatus:    {color}{icon} {status}{reset}")
    print(f"CPU Usage: {color}{check_result['value']}%{reset}")
    print(f"Timestamp: {check_result['timestamp']}")
    print(f"GCP Metric: {check_result['metric_type']}")

    # ── Diagnosis ─────────────────────────────────────────────────────────────
    print()
    print_separator()
    print("DIAGNOSIS")
    print_separator()
    print(check_result["diagnosis"])

    # ── Top processes (if elevated) ───────────────────────────────────────────
    top_procs = check_result.get("details", {}).get("top_processes", [])
    if top_procs:
        print()
        print_separator()
        print("TOP CPU-CONSUMING PROCESSES")
        print_separator()
        print(f"  {'PID':<8} {'NAME':<25} {'CPU%':<8} {'MEM%':<8} STATUS")
        print(f"  {'─'*7} {'─'*24} {'─'*7} {'─'*7} {'─'*10}")
        for proc in top_procs:
            print(
                f"  {proc['pid']:<8} {proc['name'][:24]:<25} "
                f"{proc['cpu_percent']:<8} {proc['memory_percent']:<8} {proc['status']}"
            )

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
        description="CloudGuard Phase 1 — High CPU Detection"
    )
    parser.add_argument(
        "--threshold-warning",
        type=float,
        default=DEFAULT_CPU_THRESHOLD_WARNING,
        help=f"CPU %% warning threshold (default: {DEFAULT_CPU_THRESHOLD_WARNING})"
    )
    parser.add_argument(
        "--threshold-critical",
        type=float,
        default=DEFAULT_CPU_THRESHOLD_CRITICAL,
        help=f"CPU %% critical threshold (default: {DEFAULT_CPU_THRESHOLD_CRITICAL})"
    )
    args = parser.parse_args()

    print(f"\nRunning CPU check...")
    print(f"Thresholds — WARNING: {args.threshold_warning}%  |  CRITICAL: {args.threshold_critical}%")

    # Run the check
    check_result = run_check(
        warning_threshold=args.threshold_warning,
        critical_threshold=args.threshold_critical,
    )

    # Run root cause analysis
    rca_result = analyze(check_result)

    # Display the results
    print_result(check_result, rca_result)

    # Exit with non-zero code if the check failed (useful for scripts/CI)
    sys.exit(0 if check_result["passed"] else 1)


if __name__ == "__main__":
    main()
