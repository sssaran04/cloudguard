"""
cloudguard.py
─────────────────────────────────────────────────────────────────────────────
CloudGuard — GCP Infrastructure Health & Troubleshooting Assistant
Main Entry Point

PHASE: 0 (Scaffold — not yet functional)
STATUS: Placeholder — will be fleshed out in Phase 6 (Engine Integration)

This file is the single command you run to start CloudGuard:
    python cloudguard.py

What it will eventually do (per phase):
    Phase 1-5: Each check module runs independently
    Phase 6:   This engine ties them all together
    Phase 7:   Launches the dashboard
    Phase 8:   Triggers report generation
"""

import sys
import os

# ── Force UTF-8 output on Windows (prevents UnicodeEncodeError with checkmarks) ──
# Windows terminals default to cp1252 which can't encode Unicode symbols.
# Reconfiguring stdout to UTF-8 fixes this cleanly.
if sys.platform == "win32":
    sys.stdout.reconfigure(encoding="utf-8", errors="replace")

# ── Ensure we can import from subdirectories ───────────────────────────────────
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))


def main():
    """
    CloudGuard main entry point.
    Phase 0: Just confirms the project structure is working.
    """
    print("=" * 60)
    print("  CloudGuard — GCP Infrastructure Health Assistant")
    print("  Phase 0: Project Setup Complete")
    print("=" * 60)
    print()
    print("✓ GCP Simulation Layer loaded")
    print("✓ Project structure ready")
    print()
    print("Next: Phase 1 — High CPU Detection")
    print()
    print("To start the simulated VM:")
    print("  docker compose up -d")
    print()
    print("For help, see README.md and documentation.txt")

    # ── Verify gcp_sim imports work ────────────────────────────────────────────
    try:
        from gcp_sim import monitoring_client, logging_client
        mon = monitoring_client.get_client()
        log = logging_client.get_client()
        print()
        print("✓ monitoring_client: OK (SimulatedMonitoringClient)")
        print("✓ logging_client:    OK (SimulatedLoggingClient)")
    except ImportError as e:
        print(f"✗ Import error: {e}")
        print("  Run: pip install -r requirements.txt")
        sys.exit(1)


if __name__ == "__main__":
    main()
