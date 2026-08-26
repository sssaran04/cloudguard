"""
checks/run_service_check.py
─────────────────────────────────────────────────────────────────────────────
Phase 5 — Runner Script for System Service Health Check

Run this directly to execute the check and see its output:
    python checks/run_service_check.py
"""

import sys
import os

# ── Path setup ────────────────────────────────────────────────────────────────
_PROJECT_ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
if _PROJECT_ROOT not in sys.path:
    sys.path.insert(0, _PROJECT_ROOT)

if sys.platform == "win32":
    sys.stdout.reconfigure(encoding="utf-8", errors="replace")

from checks.service_health_check import run_check
from rca.service_health_rca import analyze
from checks.base import Status


def print_separator(char="─", width=60):
    print(char * width)


def print_result(check_result: dict, rca_result: dict):
    """Print a clean, readable version of the check + RCA results."""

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
    print(f"Health Score:    {check_result['value']:.0f}%")
    print(f"Timestamp:       {check_result['timestamp']}")
    print(f"GCP Metric:      {check_result['metric_type']}")

    # ── Diagnosis ─────────────────────────────────────────────────────────────
    print()
    print_separator()
    print("DIAGNOSIS")
    print_separator()
    print(check_result["diagnosis"])

    # ── Service Details ───────────────────────────────────────────────────────
    service_status = details.get("service_status", [])
    if service_status:
        print()
        print_separator()
        print("SERVICE STATUS DETAILS")
        print_separator()
        print(f"  {'SERVICE':<10} {'PORT':<6} {'SYSTEMD':<12} {'LISTENING':<10}")
        print(f"  {'─'*7}    {'─'*4}   {'─'*7}      {'─'*9}")
        for s in service_status:
            port = str(s['expected_port'])
            state = s['systemd_state']
            listening = "YES" if s['is_listening'] else "NO"
            
            # Colorize the output
            state_color = "\033[92m" if state == "active" else "\033[91m"
            list_color = "\033[92m" if s['is_listening'] else "\033[91m"
            
            print(f"  {s['service']:<10} {port:<6} {state_color}{state:<12}{reset} {list_color}{listening:<10}{reset}")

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
    print("\nRunning System Service Health Check...")
    
    check_result = run_check()
    rca_result = analyze(check_result)
    print_result(check_result, rca_result)

    sys.exit(0 if check_result["passed"] else 1)


if __name__ == "__main__":
    main()
