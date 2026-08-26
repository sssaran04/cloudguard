"""
engine/core.py
─────────────────────────────────────────────────────────────────────────────
Phase 6 — The Unified Engine

WHAT THIS DOES:
    This is the core orchestrator of CloudGuard. It knows about all available
    health checks and their corresponding Root Cause Analysis (RCA) modules.
    It exposes a single `run_all()` function that executes every check, runs
    RCA on the failing ones, and returns a unified report.

REAL GCP EQUIVALENT:
    In GCP, you might have multiple alerts configured in Cloud Monitoring.
    When a VM is flagged as "unhealthy", a Cloud Function or Cloud Run service
    could trigger this exact engine to automatically gather diagnostic data
    across all vectors (CPU, Disk, Logs, Services) and generate a comprehensive
    incident report before waking up an on-call engineer.
"""

from checks import (
    cpu_check,
    disk_check,
    nginx_check,
    ssh_auth_check,
    service_health_check
)

from rca import (
    cpu_rca,
    disk_rca,
    nginx_rca,
    ssh_auth_rca,
    service_health_rca
)

from checks.base import Status

# Registry linking check functions to their corresponding RCA analysis functions
_REGISTRY = [
    {
        "id": "cpu",
        "name": "High CPU Usage",
        "run": cpu_check.run_check,
        "analyze": cpu_rca.analyze,
    },
    {
        "id": "disk",
        "name": "Disk Nearly Full",
        "run": disk_check.run_check,
        "analyze": disk_rca.analyze,
    },
    {
        "id": "nginx",
        "name": "Nginx Error Rate",
        "run": nginx_check.run_check,
        "analyze": nginx_rca.analyze,
    },
    {
        "id": "ssh",
        "name": "SSH Auth Failures",
        "run": ssh_auth_check.run_check,
        "analyze": ssh_auth_rca.analyze,
    },
    {
        "id": "service",
        "name": "System Service Health",
        "run": service_health_check.run_check,
        "analyze": service_health_rca.analyze,
    },
]

def run_all(checks_to_run: list[str] = None) -> list[dict]:
    """
    Run all registered health checks (or a specific subset) and their RCAs.
    
    Args:
        checks_to_run: Optional list of check IDs to run (e.g., ["cpu", "disk"]).
                       If None, runs all checks.
                       
    Returns:
        A list of dictionaries. Each dict contains:
            - 'check_id': The short ID (e.g., "cpu")
            - 'check_result': The output from the check (from make_result)
            - 'rca_result': The output from the RCA engine
    """
    results = []
    
    for check in _REGISTRY:
        if checks_to_run is not None and check["id"] not in checks_to_run:
            continue
            
        # 1. Run the health check
        try:
            check_result = check["run"]()
        except Exception as e:
            # If a check crashes completely, wrap it in an ERROR status
            check_result = {
                "check_name": check["name"],
                "status": Status.ERROR,
                "passed": False,
                "diagnosis": f"Check crashed internally: {e}",
                "value": None,
                "unit": "error"
            }
            
        # 2. Run Root Cause Analysis (even on OK, some rules might apply)
        try:
            rca_result = check["analyze"](check_result)
        except Exception as e:
            rca_result = {
                "root_cause": f"RCA crashed internally: {e}",
                "confidence": "NONE",
                "action_steps": [],
                "gcp_runbook_equivalent": ""
            }
            
        results.append({
            "check_id": check["id"],
            "check_result": check_result,
            "rca_result": rca_result,
        })
        
    return results

def get_available_checks() -> list[str]:
    """Return a list of all registered check IDs."""
    return [c["id"] for c in _REGISTRY]
