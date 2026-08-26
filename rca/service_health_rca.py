"""
rca/service_health_rca.py
─────────────────────────────────────────────────────────────────────────────
Phase 5 — Root Cause Analysis for System Service Health
"""

from checks.base import Status

def make_rca_result(
    root_cause: str,
    confidence: str,
    action_steps: list[str],
    gcp_runbook_equivalent: str = "",
) -> dict:
    return {
        "root_cause":             root_cause,
        "confidence":             confidence,
        "action_steps":           action_steps,
        "gcp_runbook_equivalent": gcp_runbook_equivalent,
    }


def _rule_all_ok(check_result: dict) -> dict | None:
    if check_result.get("status") == Status.OK:
        return make_rca_result(
            root_cause="All core system services are running correctly.",
            confidence="HIGH",
            action_steps=["No action required."],
        )
    return None


def _rule_service_stopped(check_result: dict) -> dict | None:
    failed = check_result.get("details", {}).get("failed_services", [])
    if not failed:
        return None
        
    # Check if a service is just completely stopped/failed
    stopped_services = [s for s in failed if not s["is_running"]]
    
    if stopped_services:
        names = [s["service"] for s in stopped_services]
        actions = []
        for s in stopped_services:
            name = s["service"]
            actions.append(f"1. Check {name} crash logs: 'journalctl -u {name} --no-pager | tail -n 20'")
            actions.append(f"2. Attempt to restart {name}: 'systemctl restart {name}'")
            
        return make_rca_result(
            root_cause=f"The following services have crashed or are stopped: {', '.join(names)}.",
            confidence="HIGH",
            action_steps=actions,
            gcp_runbook_equivalent=(
                "On GCP: If a service crashes constantly, check the Cloud Logging "
                f"logs for the VM:\n  resource.type=\"gce_instance\" AND logName=~\".*syslog.*\"\n"
                f"Alternatively, SSH in via IAP: gcloud compute ssh my-instance"
            ),
        )
    return None


def _rule_service_running_but_not_listening(check_result: dict) -> dict | None:
    failed = check_result.get("details", {}).get("failed_services", [])
    if not failed:
        return None
        
    # Service is active in systemd, but not bound to its port
    zombie_services = [s for s in failed if s["is_running"] and not s["is_listening"]]
    
    if zombie_services:
        names = [s["service"] for s in zombie_services]
        actions = []
        for s in zombie_services:
            name = s["service"]
            port = s["expected_port"]
            actions.append(f"1. Verify {name} config is set to listen on port {port}.")
            actions.append(f"2. Check if another process stole port {port}: 'ss -tulnp | grep :{port}'")
            actions.append(f"3. Reload {name}: 'systemctl reload {name}'")
            
        return make_rca_result(
            root_cause=f"Configuration Error. These services are 'running' but NOT listening on their expected ports: {', '.join(names)}.",
            confidence="HIGH",
            action_steps=actions,
            gcp_runbook_equivalent=(
                "On GCP: The Cloud Load Balancer health checks will fail if the service "
                "isn't bound to the port. SSH into the instance and verify the application "
                "configuration files (e.g. nginx.conf)."
            ),
        )
    return None


_SERVICE_RULES = [
    _rule_all_ok,
    _rule_service_stopped,
    _rule_service_running_but_not_listening,
]


def analyze(check_result: dict) -> dict:
    for rule in _SERVICE_RULES:
        result = rule(check_result)
        if result is not None:
            return result

    return make_rca_result(
        root_cause="Unknown service failure pattern.",
        confidence="LOW",
        action_steps=["Manually inspect the VM services."],
    )
