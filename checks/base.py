"""
checks/base.py
─────────────────────────────────────────────────────────────────────────────
Common Result Format for All CloudGuard Health Checks

Every health check (CPU, Disk, HTTP, SSH, Crash) returns a dict built by
make_result(). This gives the dashboard, RCA engine, and report generator
a single predictable shape to work with — regardless of which check ran.

WHY A COMMON FORMAT:
    In real GCP, Cloud Monitoring returns every alert in the same
    AlertPolicy structure. Similarly, we standardize check output so
    the engine that consumes them (Phase 6) doesn't need special handling
    per check type.

INTERVIEW TALKING POINT:
    "All five health checks return the same data shape. The dashboard and
     report generator don't know which check produced the result — they
     just read status, diagnosis, and recommendation. This is the same
     principle as GCP's AlertPolicy: one schema for all alert types."
"""

from datetime import datetime, timezone
from typing import Any, Optional


# ─── Status Constants ─────────────────────────────────────────────────────────
# These mirror the severity levels in GCP's Cloud Monitoring alert policies.
# Real GCP alert severities: CRITICAL, ERROR, WARNING, OK (no alert)

class Status:
    OK       = "OK"        # Check passed — no action needed
    WARNING  = "WARNING"   # Threshold approaching — watch it
    CRITICAL = "CRITICAL"  # Threshold exceeded — action required
    ERROR    = "ERROR"     # Check itself failed to run (e.g., permission error)
    UNKNOWN  = "UNKNOWN"   # Couldn't determine status


def make_result(
    check_name: str,
    status: str,
    value: Any,
    unit: str,
    diagnosis: str,
    recommendation: str,
    details: Optional[dict] = None,
    metric_type: Optional[str] = None,
) -> dict:
    """
    Build a standardized check result dict.

    This is the single result format all checks return.
    The dashboard, RCA engine, and report generator all read this shape.

    Args:
        check_name:      Human-readable name, e.g. "High CPU Detection"
        status:          One of Status.OK / WARNING / CRITICAL / ERROR / UNKNOWN
        value:           The measured value (e.g., 94.2 for CPU percent)
        unit:            Unit of the value (e.g., "percent", "GB", "port")
        diagnosis:       Plain-English description of what was found
        recommendation:  Plain-English action to take (empty string if OK)
        details:         Optional dict with extra data (e.g., top processes list)
        metric_type:     GCP metric name this maps to (for documentation clarity)

    Returns:
        dict: Standardized result that any CloudGuard consumer can read.

    Example:
        {
            "check_name": "High CPU Detection",
            "status": "CRITICAL",
            "value": 94.2,
            "unit": "percent",
            "diagnosis": "CPU usage is critically high at 94.2%.",
            "recommendation": "Investigate python.exe (PID 1234, 87.1% CPU).",
            "details": {"top_processes": [...]},
            "metric_type": "compute.googleapis.com/instance/cpu/utilization",
            "timestamp": "2024-01-15T09:05:30Z",
            "passed": False
        }
    """
    return {
        "check_name":     check_name,
        "status":         status,
        "value":          value,
        "unit":           unit,
        "diagnosis":      diagnosis,
        "recommendation": recommendation,
        "details":        details or {},
        "metric_type":    metric_type or "",
        # ISO 8601 timestamp in UTC — matches Cloud Monitoring's timestamp format
        "timestamp":      datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ"),
        # Convenience boolean — True only when status is OK
        "passed":         status == Status.OK,
    }
