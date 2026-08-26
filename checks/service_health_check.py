"""
checks/service_health_check.py
─────────────────────────────────────────────────────────────────────────────
Phase 5 — System Service Health Check (Nginx & SSH)

WHAT THIS DOES:
    1. Connects to the VM (via gcp_sim.vm_executor).
    2. Runs low-level bash commands (`systemctl is-active`, `ss -tuln`) to verify 
       core system services are running and bound to the correct ports.
    3. Returns a structured health report.

REAL GCP EQUIVALENT:
    On GCP, you can monitor service health in two ways:
    1. Cloud Monitoring Ops Agent: Configured to report if a process (`nginx`)
       is running (`agent.googleapis.com/processes/count_by_state`).
    2. Google OS Config / VM Manager: Runs compliance checks across your fleet.
    This check acts like a diagnostic script you'd run when the load balancer
    reports the VM is unhealthy, helping you quickly identify if the service
    crashed or just isn't listening on the right port.
"""

import config
from checks.base import make_result, Status

# The services we consider critical for this web server VM
CRITICAL_SERVICES = {
    "nginx": {"port": 80},
    "sshd":  {"port": 22},
}

def _check_service_running(service_name: str) -> tuple[bool, str]:
    """
    Check if a systemd service is active.
    Returns (is_running, state_string).
    """
    # Run: systemctl is-active <service>
    executor = config.get_vm_executor()
    res = executor.run_on_vm(["systemctl", "is-active", service_name])
    
    # stdout is typically "active\n" or "inactive\n" or "failed\n"
    state = res.stdout.strip()
    
    if res.returncode == 0 and state == "active":
        return True, "active"
    
    # If not active, try to get a better status string
    if not state:
        state = res.stderr.strip() or "unknown"
        
    return False, state


def _check_port_listening(port: int) -> bool:
    """
    Check if ANY process is listening on the given TCP port.
    """
    # Run: ss -tuln | grep ':<port> '
    # Since we can't reliably pipe in vm_executor without bash -c, we'll do it cleanly:
    executor = config.get_vm_executor()
    res = executor.run_on_vm(["bash", "-c", f"ss -tuln | grep ':{port} '"])
    
    # If grep finds something, it returns 0.
    return res.returncode == 0


def run_check() -> dict:
    """
    Run the Service Health Check.
    """
    failed_services = []
    service_details = []
    
    total_services = len(CRITICAL_SERVICES)
    running_count = 0
    
    for service, config in CRITICAL_SERVICES.items():
        is_running, state = _check_service_running(service)
        is_listening = _check_port_listening(config["port"])
        
        detail = {
            "service": service,
            "expected_port": config["port"],
            "is_running": is_running,
            "systemd_state": state,
            "is_listening": is_listening
        }
        
        service_details.append(detail)
        
        if is_running and is_listening:
            running_count += 1
        else:
            failed_services.append(detail)
            
    # ── Determine Status ──────────────────────────────────────────────────────
    if len(failed_services) == 0:
        status = Status.OK
        diagnosis = f"All {total_services} critical system services (nginx, sshd) are running and listening."
        recommendation = ""
    else:
        status = Status.CRITICAL
        names = [s["service"] for s in failed_services]
        diagnosis = f"Critical services failing: {', '.join(names)}. They are either stopped or not listening on expected ports."
        recommendation = "Check the RCA section for specific commands to restart services and view crash logs."
        
    # Calculate a simple "percentage healthy" score (0, 50, 100)
    health_score = (running_count / total_services) * 100

    return make_result(
        check_name="System Service Health",
        status=status,
        value=health_score,
        unit="percent",
        diagnosis=diagnosis,
        recommendation=recommendation,
        details={
            "service_status": service_details,
            "failed_services": failed_services
        },
        metric_type="agent.googleapis.com/processes/count_by_state",
    )
