#!/usr/bin/env bash
# scripts/check_ports.sh
# ─────────────────────────────────────────────────────────────────────────────
# PURPOSE:
#   Check which ports are actively listening on the system.
#   Called by HTTP and SSH health checks to verify that services are
#   actually bound to their expected ports.
#
# REAL GCP EQUIVALENT:
#   On a real GCP VM, you'd SSH in and run this. Port listening is a local
#   OS concern — GCP's firewall rules control which ports are REACHABLE
#   from outside, but a port must also be LISTENING locally for a service
#   to be accessible. Both must be true for connectivity to work.
#
# USAGE:
#   bash scripts/check_ports.sh 80     → check if port 80 is listening
#   bash scripts/check_ports.sh 22     → check if port 22 is listening
#   bash scripts/check_ports.sh        → list all listening ports
#
# EXIT CODES:
#   0 — Port is listening (when PORT argument given)
#   1 — Port is NOT listening (when PORT argument given)
# ─────────────────────────────────────────────────────────────────────────────

set -euo pipefail

PORT="${1:-}"  # Optional port argument

if [[ -z "$PORT" ]]; then
    # No port specified — list all listening TCP ports
    # 'ss' is the modern replacement for netstat
    # -t = TCP, -l = listening, -n = numeric (no DNS lookup), -p = show process
    echo "All listening TCP ports:"
    ss -tlnp 2>/dev/null || netstat -tlnp 2>/dev/null || echo "Neither ss nor netstat available"
    exit 0
fi

# Check if a specific port is listening
# 'ss -tlnp' with grep on the port number
if ss -tlnp 2>/dev/null | grep -q ":${PORT}\b"; then
    echo "LISTENING:${PORT}"
    exit 0
elif netstat -tlnp 2>/dev/null | grep -q ":${PORT}\b"; then
    # Fallback to netstat if ss isn't available
    echo "LISTENING:${PORT}"
    exit 0
else
    echo "NOT_LISTENING:${PORT}"
    exit 1
fi
