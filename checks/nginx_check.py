"""
checks/nginx_check.py
─────────────────────────────────────────────────────────────────────────────
Phase 3 — Nginx Error Log Check

WHAT THIS DOES:
    1. Queries the (simulated) Cloud Logging client for recent Nginx logs
    2. Parses the logs to identify HTTP 5xx (server error) response codes
    3. Calculates an error rate (% of requests resulting in 5xx errors)
    4. Returns a standard health check result

REAL GCP EQUIVALENT:
    On real GCP, you would use Cloud Monitoring's log-based metrics.
    You create a metric in Cloud Logging:
        resource.type="gce_instance"
        logName="projects/my-project/logs/nginx-access"
        jsonPayload.status>="500"
    Then you create an AlertPolicy that triggers when that metric goes
    above a threshold (e.g., > 5% error rate for 5 minutes).
    Our check simulates evaluating that log-based metric locally.

INTERVIEW TALKING POINT:
    "For application health, we use log-based metrics. The check queries
     recent logs, parses out the HTTP status codes, and calculates an error
     rate. If 5xx errors spike, it triggers the RCA module. This mimics
     how you build log-based alerts in GCP Cloud Operations."
"""

import re
import datetime
from typing import Optional

from gcp_sim import logging_client
from checks.base import make_result, Status


# ─── Configuration ────────────────────────────────────────────────────────────
# We define thresholds as a percentage of total requests that are 5xx errors
DEFAULT_NGINX_THRESHOLD_WARNING  = 5.0    # 5% error rate -> WARNING
DEFAULT_NGINX_THRESHOLD_CRITICAL = 10.0   # 10% error rate -> CRITICAL

# The Nginx combined log format typically looks like this:
# 127.0.0.1 - - [26/Aug/2026:12:00:00 +0000] "GET /api HTTP/1.1" 502 524 "-" "curl/7.68.0"
# We need a regex to extract the HTTP status code (the 502 above).
# This regex looks for the quoted request string, then a space, then the status code.
_NGINX_LOG_PATTERN = re.compile(r'"\s+(\d{3})\s+')


def parse_status_code(log_line: str) -> Optional[int]:
    """
    Extract the HTTP status code from an Nginx log line.
    Returns the integer status code, or None if parsing fails.
    """
    # Cloud Logging might pass us JSON (if structured logging is on) or raw text.
    # Our sim returns raw text in the 'textPayload' field.
    match = _NGINX_LOG_PATTERN.search(log_line)
    if match:
        try:
            return int(match.group(1))
        except ValueError:
            pass
    return None


def run_check(
    warning_threshold: float = DEFAULT_NGINX_THRESHOLD_WARNING,
    critical_threshold: float = DEFAULT_NGINX_THRESHOLD_CRITICAL,
    client=None,
    lookback_minutes: int = 5,
) -> dict:
    """
    Run the Nginx Error Log health check.

    Args:
        warning_threshold:  % 5xx errors above which status becomes WARNING.
        critical_threshold: % 5xx errors above which status becomes CRITICAL.
        client:             Optional mock client for testing.
        lookback_minutes:   How many minutes of recent logs to evaluate.

    Returns:
        dict: Standardized result from checks.base.make_result()
    """
    if client is None:
        client = logging_client.get_client()

    # In a real GCP setup, we'd query logs from the last N minutes using a filter like:
    # filter_str = f'resource.type="gce_instance" AND logName="nginx-access"'
    # client.list_entries(filter_=filter_str)
    # Our sim client just reads the local nginx access log.
    
    try:
        # We read up to 1000 recent lines
        logs = client.list_entries(log_name="nginx_access", max_entries=1000)
    except Exception as e:
        return make_result(
            check_name="Nginx Error Rate",
            status=Status.ERROR,
            value=None,
            unit="percent",
            diagnosis=f"Failed to read Nginx logs: {e}",
            recommendation="Verify Nginx is running and logs are accessible.",
            metric_type="logging.googleapis.com/user/nginx_5xx_errors",
        )

    # ── Analyze Logs ──────────────────────────────────────────────────────────
    total_requests = 0
    error_5xx_count = 0
    error_4xx_count = 0
    status_breakdown = {}  # E.g., {200: 50, 502: 10, 404: 5}

    for entry in logs:
        # Our sim returns the raw log line in text_payload, matching Cloud Logging structure
        text = entry.get("text_payload", "")
        status_code = parse_status_code(text)
        
        if status_code:
            total_requests += 1
            status_breakdown[status_code] = status_breakdown.get(status_code, 0) + 1
            
            if 500 <= status_code < 600:
                error_5xx_count += 1
            elif 400 <= status_code < 500:
                error_4xx_count += 1

    # ── Calculate Error Rate ──────────────────────────────────────────────────
    if total_requests == 0:
        error_rate = 0.0
    else:
        error_rate = (error_5xx_count / total_requests) * 100.0

    # ── Determine Status ──────────────────────────────────────────────────────
    if error_rate >= critical_threshold:
        status = Status.CRITICAL
    elif error_rate >= warning_threshold:
        status = Status.WARNING
    else:
        status = Status.OK

    # ── Build Diagnosis ───────────────────────────────────────────────────────
    if total_requests == 0:
        diagnosis = "No Nginx traffic recorded in the evaluated time window."
        recommendation = ""
    elif status == Status.OK:
        diagnosis = (
            f"Nginx error rate is normal at {error_rate:.1f}%. "
            f"Evaluated {total_requests} requests. "
            f"({error_5xx_count} 5xx errors)."
        )
        recommendation = ""
    else:
        diagnosis = (
            f"Nginx 5xx error rate is elevated at {error_rate:.1f}% "
            f"({error_5xx_count} errors out of {total_requests} requests). "
            f"This indicates a server-side failure or upstream crash."
        )
        recommendation = (
            "Review the specific 5xx error codes to determine the root cause "
            "(e.g., 502 Bad Gateway vs 500 Internal Server Error)."
        )

    # ── Sort top error codes for details ──────────────────────────────────────
    # Filter to just errors, sort by frequency descending
    top_errors = sorted(
        [{"code": k, "count": v} for k, v in status_breakdown.items() if k >= 400],
        key=lambda x: x["count"],
        reverse=True
    )

    return make_result(
        check_name="Nginx Error Rate",
        status=status,
        value=round(error_rate, 1),
        unit="percent",
        diagnosis=diagnosis,
        recommendation=recommendation,
        details={
            "total_requests": total_requests,
            "error_5xx_count": error_5xx_count,
            "error_4xx_count": error_4xx_count,
            "top_error_codes": top_errors,
            "lookback_minutes": lookback_minutes,
        },
        metric_type="logging.googleapis.com/user/nginx_5xx_errors",
    )
