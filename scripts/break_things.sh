#!/usr/bin/env bash
# scripts/break_things.sh
# ─────────────────────────────────────────────────────────────────────────────
# PURPOSE:
#   Demo script — intentionally "breaks" the simulated VM in various ways
#   so you can demonstrate CloudGuard detecting and diagnosing issues live.
#
# USAGE (run inside the Docker container via: docker compose exec cloudguard-vm bash):
#   bash scripts/break_things.sh nginx_stop      → stop Nginx (simulates service crash)
#   bash scripts/break_things.sh nginx_start     → restart Nginx (fix it)
#   bash scripts/break_things.sh disk_fill       → create a large dummy file (simulates disk full)
#   bash scripts/break_things.sh disk_clear      → remove the dummy file
#   bash scripts/break_things.sh cpu_stress      → run a CPU stress loop
#   bash scripts/break_things.sh help            → show this menu
#
# NOTE: The firewall rule "break" is done by editing gcp_sim/firewall_rules.json
#       directly — see the comment in that file. This script handles the
#       OS-level breaks only.
# ─────────────────────────────────────────────────────────────────────────────

set -euo pipefail

ACTION="${1:-help}"

case "$ACTION" in

  nginx_stop)
    echo "[break_things] Stopping Nginx to simulate a service crash..."
    systemctl stop nginx
    echo "[break_things] Done. Nginx is now stopped."
    echo "[break_things] Run CloudGuard to detect and diagnose this issue."
    ;;

  nginx_start)
    echo "[break_things] Starting Nginx..."
    systemctl start nginx
    echo "[break_things] Nginx is running."
    ;;

  disk_fill)
    echo "[break_things] Creating a 2GB dummy file to simulate disk pressure..."
    # dd creates a file filled with zeros — 2GB = 2048 blocks of 1MB
    dd if=/dev/zero of=/tmp/cloudguard_dummy_fill bs=1M count=2048 2>&1
    echo "[break_things] Done. Run CloudGuard disk check to detect this."
    ;;

  disk_clear)
    echo "[break_things] Removing dummy fill file..."
    rm -f /tmp/cloudguard_dummy_fill
    echo "[break_things] Disk restored."
    ;;

  cpu_stress)
    echo "[break_things] Running CPU stress for 60 seconds..."
    echo "[break_things] This will spike CPU — run CloudGuard in another window."
    # Run 2 infinite loops in background for 60 seconds, then kill them
    # 'yes' pipes output to /dev/null — it's a classic CPU saturator
    yes > /dev/null &
    YES_PID=$!
    yes > /dev/null &
    YES_PID2=$!
    echo "[break_things] Stressing CPU (PIDs: $YES_PID, $YES_PID2) for 60s..."
    sleep 60
    kill $YES_PID $YES_PID2 2>/dev/null || true
    echo "[break_things] CPU stress ended."
    ;;

  help|*)
    echo ""
    echo "  CloudGuard — Demo Break Script"
    echo "  ──────────────────────────────"
    echo "  Usage: bash scripts/break_things.sh <action>"
    echo ""
    echo "  Actions:"
    echo "    nginx_stop    Stop Nginx (simulates Phase 3/5 scenario)"
    echo "    nginx_start   Start Nginx (fix it)"
    echo "    disk_fill     Create 2GB dummy file (simulates Phase 2 scenario)"
    echo "    disk_clear    Remove dummy file"
    echo "    cpu_stress    Spike CPU for 60s (simulates Phase 1 scenario)"
    echo ""
    echo "  Firewall break: Edit gcp_sim/firewall_rules.json — set"
    echo "    'disabled': true on the allow-http or allow-ssh rule."
    echo ""
    ;;
esac
