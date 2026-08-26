#!/usr/bin/env bash
# scripts/check_nginx_status.sh
# ─────────────────────────────────────────────────────────────────────────────
# PURPOSE:
#   Check whether Nginx is running using systemctl.
#   Called by the Python health check modules when they need a low-level
#   service status that Python alone can't check cleanly.
#
# REAL GCP EQUIVALENT:
#   On a real GCP VM you'd SSH in and run this same script. You could also
#   check via the Cloud Monitoring agent, which exposes process metrics.
#   On GCP you might automate this with:
#     gcloud compute ssh web-server-01 -- 'systemctl is-active nginx'
#
# USAGE (inside the Docker container):
#   bash scripts/check_nginx_status.sh
#
# EXIT CODES:
#   0 — Nginx is active (running)
#   1 — Nginx is not active
# ─────────────────────────────────────────────────────────────────────────────

set -euo pipefail  # Exit on error, undefined vars, pipe failures

# Check if nginx service is active
if systemctl is-active --quiet nginx; then
    echo "RUNNING"
    exit 0
else
    # Get the actual state (stopped, failed, activating, etc.)
    STATE=$(systemctl is-active nginx 2>/dev/null || true)
    echo "NOT_RUNNING:${STATE}"
    exit 1
fi
