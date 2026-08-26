"""
cloudguard.py
─────────────────────────────────────────────────────────────────────────────
CloudGuard — GCP Infrastructure Health & Troubleshooting Assistant
─────────────────────────────────────────────────────────────────────────────

This is the main entry point for the CloudGuard tool.

Usage:
    python cloudguard.py              # Runs all checks
    python cloudguard.py --check cpu  # Runs only the CPU check
    
Phase 6 uses a simple text output. Later phases will introduce a Dashboard
and a generated Incident Report.
"""

import argparse
import sys
import os
import time

# Ensure imports work regardless of where the script is run from
_PROJECT_ROOT = os.path.dirname(os.path.abspath(__file__))
if _PROJECT_ROOT not in sys.path:
    sys.path.insert(0, _PROJECT_ROOT)

if sys.platform == "win32":
    sys.stdout.reconfigure(encoding="utf-8", errors="replace")

from engine.core import run_all, get_available_checks
from checks.base import Status


def print_separator(char="─", width=80):
    print(char * width)


def main():
    parser = argparse.ArgumentParser(
        description="CloudGuard - Infrastructure Health & Troubleshooting Assistant"
    )
    parser.add_argument(
        "--check",
        choices=["all"] + get_available_checks(),
        default="all",
        help="Specific check to run, or 'all' to run everything."
    )
    parser.add_argument(
        "--dashboard",
        action="store_true",
        help="Launch the Web Dashboard (Phase 7)"
    )
    parser.add_argument(
        "--report",
        action="store_true",
        help="Generate a Markdown Post-Mortem Report (Phase 8)"
    )
    args = parser.parse_args()

    if args.dashboard:
        print_separator("═")
        print("  ☁️  CLOUDGUARD DASHBOARD INITIALIZING...")
        print_separator("═")
        print("Starting local web server on http://localhost:5000")
        
        # We import here so we don't crash if flask isn't installed and they just want CLI
        try:
            from dashboard.app import start_server
            start_server()
        except ImportError:
            print("\n[!] Flask is not installed. Run: pip install flask\n")
            sys.exit(1)
            
        sys.exit(0)

    print_separator("═")
    print("  ☁️  CLOUDGUARD INITIALIZING...")
    print_separator("═")

    checks_to_run = None if args.check == "all" else [args.check]

    print(f"Starting diagnostic engine... (Targeting: {args.check})")
    start_time = time.time()
    
    # ── Execute the Unified Engine ─────────────────────────────────────────────
    results = run_all(checks_to_run)
    
    elapsed = time.time() - start_time
    print(f"Diagnostics completed in {elapsed:.2f} seconds.\n")

    # ── Print Simple Summary (Phase 6) ─────────────────────────────────────────
    # We will expand this massively in Phase 7 (Dashboard) and Phase 8 (Reports).
    
    criticals = []
    warnings = []
    oks = []
    
    for r in results:
        status = r["check_result"]["status"]
        if status in (Status.CRITICAL, Status.ERROR):
            criticals.append(r)
        elif status == Status.WARNING:
            warnings.append(r)
        else:
            oks.append(r)
            
    print_separator()
    print(f"  DIAGNOSTIC SUMMARY ({len(results)} Checks Run)")
    print_separator()
    
    for r in oks:
        name = r["check_result"]["check_name"]
        print(f"  [\033[92m  OK  \033[0m] {name}")
        
    for r in warnings:
        name = r["check_result"]["check_name"]
        rca  = r["rca_result"]["root_cause"]
        print(f"  [\033[93m WARN \033[0m] {name}")
        print(f"           ↳ RCA: {rca}")
        
    for r in criticals:
        name = r["check_result"]["check_name"]
        rca  = r["rca_result"]["root_cause"]
        print(f"  [\033[91m CRIT \033[0m] {name}")
        print(f"           ↳ RCA: {rca}")
        
    print_separator("═")
    
    if args.report:
        try:
            from engine.report_generator import generate_report
            report_path = generate_report(results)
            print(f"\n\033[92m✓ Post-Mortem Report Generated:\033[0m")
            print(f"  {report_path}\n")
        except ImportError as e:
            print(f"\n[!] Failed to load report generator: {e}")
            print("  Make sure jinja2 is installed: pip install jinja2\n")
    
    if criticals or warnings:
        print("\n\033[93mIssues were found! Run with Phase 7/8 dashboard for detailed runbooks.\033[0m\n")
        sys.exit(1)
    else:
        print("\n\033[92mAll systems healthy. No action required.\033[0m\n")
        sys.exit(0)


if __name__ == "__main__":
    main()
