"""
checks/run_disk_check.py
─────────────────────────────────────────────────────────────────────────────
Phase 2 — Runner Script for Disk Nearly Full Check

Run this directly to execute the disk check and see its output:
    python checks/run_disk_check.py
    python checks/run_disk_check.py --threshold-critical 5   # low threshold for demo
    python checks/run_disk_check.py --path C:\\Users          # scan a specific folder
"""

import sys
import os
import argparse

# ── Path setup ────────────────────────────────────────────────────────────────
# This script lives at: <project_root>/checks/run_disk_check.py
# We need <project_root> on sys.path so that:
#   'checks.disk_check', 'checks.base', 'rca.disk_rca', 'gcp_sim.*'
# all resolve correctly as package-qualified imports.
_PROJECT_ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
if _PROJECT_ROOT not in sys.path:
    sys.path.insert(0, _PROJECT_ROOT)

if sys.platform == "win32":
    sys.stdout.reconfigure(encoding="utf-8", errors="replace")


from checks.disk_check import (
    run_check,
    DEFAULT_DISK_THRESHOLD_WARNING,
    DEFAULT_DISK_THRESHOLD_CRITICAL,
    get_disk_path,
)
from rca.disk_rca import analyze
from checks.base import Status


def print_separator(char="─", width=60):
    print(char * width)


def print_result(check_result: dict, rca_result: dict):
    """Print a clean, readable version of the disk check + RCA results."""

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
    detail = check_result.get("details", {})
    summary = detail.get("disk_summary", {})

    print()
    print_separator("═")
    print(f"  CLOUDGUARD — {check_result['check_name'].upper()}")
    print_separator("═")

    # ── Main metrics ──────────────────────────────────────────────────────────
    print(f"\nStatus:     {color}{icon} {status}{reset}")
    print(f"Path:       {detail.get('path', 'N/A')}")
    print(f"Disk Usage: {color}{check_result['value']}%{reset}")
    print(f"Used:       {summary.get('used_human', 'N/A')} / {summary.get('total_human', 'N/A')}")
    print(f"Free:       {summary.get('free_human', 'N/A')}")
    print(f"Timestamp:  {check_result['timestamp']}")
    print(f"GCP Metric: {check_result['metric_type']}")

    # ── Diagnosis ─────────────────────────────────────────────────────────────
    print()
    print_separator()
    print("DIAGNOSIS")
    print_separator()
    print(check_result["diagnosis"])

    # ── Top large items ───────────────────────────────────────────────────────
    top_items = detail.get("top_large_items", [])
    if top_items:
        print()
        print_separator()
        print("LARGEST FILES / DIRECTORIES")
        print_separator()
        print(f"  {'SIZE':<12} {'TYPE':<12} {'CATEGORY':<12} PATH")
        print(f"  {'─'*11} {'─'*11} {'─'*11} {'─'*20}")
        for item in top_items:
            # Truncate long paths for readability
            path_display = item["path"]
            if len(path_display) > 50:
                path_display = "..." + path_display[-47:]
            print(
                f"  {item['size_human']:<12} {item['type']:<12} "
                f"{item['category']:<12} {path_display}"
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
        description="CloudGuard Phase 2 — Disk Nearly Full Check"
    )
    parser.add_argument(
        "--threshold-warning",
        type=float,
        default=DEFAULT_DISK_THRESHOLD_WARNING,
        help=f"Disk %% warning threshold (default: {DEFAULT_DISK_THRESHOLD_WARNING})"
    )
    parser.add_argument(
        "--threshold-critical",
        type=float,
        default=DEFAULT_DISK_THRESHOLD_CRITICAL,
        help=f"Disk %% critical threshold (default: {DEFAULT_DISK_THRESHOLD_CRITICAL})"
    )
    parser.add_argument(
        "--path",
        type=str,
        default=None,
        help=f"Filesystem path to check (default: auto-detected — {get_disk_path()})"
    )
    args = parser.parse_args()

    scan_path = args.path or get_disk_path()
    print(f"\nRunning Disk check on path: {scan_path}")
    print(f"Thresholds — WARNING: {args.threshold_warning}%  |  CRITICAL: {args.threshold_critical}%")
    print("(Scanning filesystem for large files — may take a few seconds...)")

    check_result = run_check(
        warning_threshold=args.threshold_warning,
        critical_threshold=args.threshold_critical,
        path=scan_path,
    )
    rca_result = analyze(check_result)
    print_result(check_result, rca_result)

    sys.exit(0 if check_result["passed"] else 1)


if __name__ == "__main__":
    main()
